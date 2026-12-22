import calendar
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .models import TODO, Note, Tag, TodoList

PRIORITIES = {value for value, _ in TODO.PRIORITY_CHOICES}
NOTE_COLORS = {value for value, _ in Note.COLOR_CHOICES}
VIEWS = [
    ('all', 'All'),
    ('today', 'Today'),
    ('upcoming', 'Upcoming'),
    ('done', 'Done'),
]


# ----------------------------------------------------------------- accounts

def _claim_legacy_data(user):
    """Rows created before accounts existed go to the first account that signs up or logs in."""
    for model in (TodoList, Tag, TODO, Note):
        model.objects.filter(user__isnull=True).update(user=user)


class SignUpForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        fields = ('username', 'first_name')


class Login(LoginView):
    template_name = 'auth/login.html'
    redirect_authenticated_user = True

    def form_valid(self, form):
        _claim_legacy_data(form.get_user())
        return super().form_valid(form)


def register(request):
    if request.user.is_authenticated:
        return redirect('Todo_lists')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        _claim_legacy_data(user)
        login(request, user)
        return redirect('Todo_lists')
    return render(request, 'auth/register.html', {'form': form})


# ---------------------------------------------------------------- helpers

def _parse_date(value):
    try:
        return datetime.strptime(value, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return None


def _parse_time(value):
    try:
        return datetime.strptime(value, '%H:%M').time()
    except (TypeError, ValueError):
        return None


def _parse_month(value, today):
    try:
        parsed = datetime.strptime(value, '%Y-%m')
        return parsed.year, parsed.month
    except (TypeError, ValueError):
        return today.year, today.month


def _to_int(value):
    return int(value) if value and value.isdigit() else None


def _url(request, **changes):
    """Current query string with some parameters changed or removed."""
    params = request.GET.copy()
    for key, value in changes.items():
        if value is None:
            params.pop(key, None)
        else:
            params[key] = value
    query = params.urlencode()
    return '?' + query if query else '?'


def _back(request):
    target = request.POST.get('next', '')
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect('Todo_lists')


def _save_todo_from_post(todo, post, user):
    title = post.get('title', '').strip()
    if not title:
        return False

    todo.user = user
    todo.title = title[:200]
    due_date = _parse_date(post.get('date'))
    due_time = _parse_time(post.get('time'))
    if due_time and not due_date:
        due_date = timezone.localdate()
    todo.date = due_date
    todo.time = (
        timezone.make_aware(datetime.combine(due_date, due_time)) if due_date and due_time else None
    )

    priority = post.get('priority')
    todo.priority = priority if priority in PRIORITIES else 'medium'
    todo.todo_list = TodoList.objects.filter(user=user, pk=_to_int(post.get('todo_list'))).first()
    todo.save()

    tags = []
    for raw in post.get('tags', '').split(','):
        name = raw.strip().lstrip('#').strip()[:50]
        if not name:
            continue
        tag = Tag.objects.filter(user=user, name__iexact=name).first() or Tag.objects.create(user=user, name=name)
        if tag not in tags:
            tags.append(tag)
    todo.tags.set(tags)
    return True


# ------------------------------------------------------------- dashboard

def _calendar_context(request, today, user):
    year, month = _parse_month(request.GET.get('month'), today)
    selected = _parse_date(request.GET.get('date'))
    due_dates = set(
        TODO.objects.filter(user=user, date__year=year, date__month=month, completed=False)
        .values_list('date', flat=True)
    )

    weeks = []
    for week in calendar.Calendar(firstweekday=6).monthdayscalendar(year, month):
        row = []
        for day in week:
            if not day:
                row.append(None)
                continue
            current = today.replace(year=year, month=month, day=day)
            row.append({
                'day': day,
                'url': _url(request, date=current.isoformat(), month=f'{year}-{month:02d}'),
                'is_today': current == today,
                'is_selected': current == selected,
                'has_tasks': current in due_dates,
            })
        weeks.append(row)

    prev_year, prev_month = (year - 1, 12) if month == 1 else (year, month - 1)
    next_year, next_month = (year + 1, 1) if month == 12 else (year, month + 1)
    return {
        'year': year,
        'month_name': calendar.month_abbr[month],
        'weeks': weeks,
        'prev_url': _url(request, month=f'{prev_year}-{prev_month:02d}'),
        'next_url': _url(request, month=f'{next_year}-{next_month:02d}'),
    }


def _week_chart(today, user):
    start = today - timedelta(days=(today.weekday() + 1) % 7)  # Sunday
    days = [start + timedelta(days=i) for i in range(7)]
    counts = [TODO.objects.filter(user=user, date=day).count() for day in days]

    width, height, pad = 440, 190, 34
    top = max(4, max(counts))
    step = (width - 2 * pad) / 6
    points = []
    for index, (day, count) in enumerate(zip(days, counts)):
        points.append({
            'x': round(pad + index * step, 1),
            'y': round(height - pad - (count / top) * (height - 2 * pad), 1),
            'value': count,
            'label': day.strftime('%a'),
            'is_today': day == today,
        })
    line = ' '.join(f"{p['x']},{p['y']}" for p in points)
    area = f"{points[0]['x']},{height - pad} {line} {points[-1]['x']},{height - pad}"
    grid = [
        {'y': round(height - pad - (i / 3) * (height - 2 * pad), 1), 'label': round(top * i / 3)}
        for i in range(4)
    ]
    return {
        'points': points, 'line': line, 'area': area, 'grid': grid,
        'width': width, 'height': height, 'pad': pad, 'baseline': height - pad,
    }


@login_required
def Todo_lists(request):
    user = request.user
    now = timezone.localtime()
    today = now.date()
    all_todos = TODO.objects.filter(user=user)

    # --- filters -------------------------------------------------------
    active_list = TodoList.objects.filter(user=user, pk=_to_int(request.GET.get('list'))).first()
    active_tag = Tag.objects.filter(user=user, name=request.GET.get('tag', '')).first()
    view = request.GET.get('view', 'all')
    if view not in dict(VIEWS):
        view = 'all'
    query = request.GET.get('q', '').strip()
    selected_day = _parse_date(request.GET.get('date'))
    priority = request.GET.get('priority')

    tasks = all_todos.select_related('todo_list').prefetch_related('tags')
    if active_list:
        tasks = tasks.filter(todo_list=active_list)
    if active_tag:
        tasks = tasks.filter(tags=active_tag)
    if query:
        tasks = tasks.filter(title__icontains=query)
    if selected_day:
        tasks = tasks.filter(date=selected_day)
    if priority in PRIORITIES:
        tasks = tasks.filter(priority=priority)
    if view == 'today':
        tasks = tasks.filter(date=today, completed=False)
    elif view == 'upcoming':
        tasks = tasks.filter(completed=False).exclude(date__lte=today)
    elif view == 'done':
        tasks = tasks.filter(completed=True)
    tasks = tasks.order_by('completed', F('date').asc(nulls_last=True), F('time').asc(nulls_last=True), 'id')

    # --- stats ---------------------------------------------------------
    open_tasks = all_todos.filter(completed=False)
    total = all_todos.count()
    done = total - open_tasks.count()
    today_count = open_tasks.filter(date=today).count()
    delayed = open_tasks.filter(date__lt=today).count()
    upcoming = open_tasks.count() - today_count - delayed
    active = today_count + upcoming + delayed

    if active:
        a = today_count / active * 360
        b = a + upcoming / active * 360
        donut = (
            f'conic-gradient(var(--accent) 0deg {a:.1f}deg, var(--blue) {a:.1f}deg {b:.1f}deg, '
            f'var(--red) {b:.1f}deg 360deg)'
        )
    else:
        donut = 'conic-gradient(var(--line) 0deg 360deg)'

    next_up = open_tasks.filter(time__gte=timezone.now()).order_by('time').first()

    hour = now.hour
    greeting = 'Good morning' if hour < 12 else 'Good afternoon' if hour < 18 else 'Good evening'

    lists = [
        {
            'obj': todo_list,
            'count': todo_list.todos.filter(completed=False).count(),
            'url': f'?list={todo_list.pk}',
            'is_active': active_list == todo_list,
        }
        for todo_list in TodoList.objects.filter(user=user).order_by('name')
    ]
    tags = [
        {'name': tag.name, 'url': _url(request, tag=tag.name), 'is_active': active_tag == tag}
        for tag in Tag.objects.filter(user=user).order_by('name')
    ]
    tabs = [
        {'key': key, 'label': label, 'url': _url(request, view=key), 'is_active': view == key}
        for key, label in VIEWS
    ]

    if selected_day:
        heading = selected_day.strftime('%A, %d %B')
    elif active_list:
        heading = active_list.name
    elif active_tag:
        heading = f'#{active_tag.name}'
    else:
        heading = 'My Tasks'

    context = {
        'tasks': tasks,
        'heading': heading,
        'greeting': greeting,
        'display_name': user.first_name or user.get_username(),
        'today': today,
        'tabs': tabs,
        'lists': lists,
        'tags': tags,
        'active_list': active_list,
        'query': query,
        'has_filters': bool(active_list or active_tag or query or selected_day or priority in PRIORITIES or view != 'all'),
        'stats': {
            'total': total, 'done': done, 'remaining': total - done, 'delayed': delayed,
            'today': today_count, 'upcoming': upcoming, 'active': active,
            'percent': round(done / total * 100) if total else 0,
        },
        'donut': donut,
        'chart': _week_chart(today, user),
        'calendar': _calendar_context(request, today, user),
        'next_up': next_up,
        'notes': Note.objects.filter(user=user).order_by('-created'),
        'priorities': TODO.PRIORITY_CHOICES,
        'note_colors': Note.COLOR_CHOICES,
        'all_lists': TodoList.objects.filter(user=user).order_by('name'),
        'current_url': request.get_full_path(),
    }
    return render(request, 'Todo_lists.html', context)


# --------------------------------------------------------------- actions

@login_required
@require_POST
def add_todo(request):
    _save_todo_from_post(TODO(), request.POST, request.user)
    return _back(request)


@login_required
@require_POST
def edit_todo(request, pk):
    todo = get_object_or_404(TODO, pk=pk, user=request.user)
    _save_todo_from_post(todo, request.POST, request.user)
    return _back(request)


@login_required
@require_POST
def toggle_todo(request, pk):
    todo = get_object_or_404(TODO, pk=pk, user=request.user)
    todo.completed = not todo.completed
    todo.save(update_fields=['completed'])
    return _back(request)


@login_required
@require_POST
def delete_todo(request, pk):
    get_object_or_404(TODO, pk=pk, user=request.user).delete()
    return _back(request)


@login_required
@require_POST
def clear_completed(request):
    TODO.objects.filter(user=request.user, completed=True).delete()
    return _back(request)


@login_required
@require_POST
def add_list(request):
    name = request.POST.get('name', '').strip()[:100]
    if name:
        todo_list = (
            TodoList.objects.filter(user=request.user, name__iexact=name).first()
            or TodoList.objects.create(user=request.user, name=name)
        )
        return redirect(f'/?list={todo_list.pk}')
    return _back(request)


@login_required
@require_POST
def delete_list(request, pk):
    get_object_or_404(TodoList, pk=pk, user=request.user).delete()
    return redirect('Todo_lists')


@login_required
@require_POST
def add_note(request):
    title = request.POST.get('title', '').strip()[:100]
    if title:
        color = request.POST.get('color')
        Note.objects.create(
            user=request.user,
            title=title,
            body=request.POST.get('body', '').strip(),
            color=color if color in NOTE_COLORS else 'yellow',
        )
    return _back(request)


@login_required
@require_POST
def delete_note(request, pk):
    get_object_or_404(Note, pk=pk, user=request.user).delete()
    return _back(request)
