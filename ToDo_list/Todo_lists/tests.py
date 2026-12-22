from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import TODO, Note, Tag, TodoList


class DashboardTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.user = get_user_model().objects.create_user('val', password='pw-12345-x', first_name='Val')
        self.client.force_login(self.user)

    def test_empty_dashboard_renders(self):
        response = self.client.get(reverse('Todo_lists'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Nothing here yet')

    def test_add_todo_with_details(self):
        todo_list = TodoList.objects.create(user=self.user, name='Life')
        self.client.post(reverse('add_todo'), {
            'title': 'Wake Up',
            'date': self.today.isoformat(),
            'time': '06:30',
            'priority': 'high',
            'todo_list': todo_list.pk,
            'tags': '#Alarm, Life, alarm',
        })
        todo = TODO.objects.get()
        self.assertEqual(todo.title, 'Wake Up')
        self.assertEqual(todo.priority, 'high')
        self.assertEqual(todo.todo_list, todo_list)
        self.assertEqual(timezone.localtime(todo.time).strftime('%H:%M'), '06:30')
        self.assertEqual(sorted(todo.tags.values_list('name', flat=True)), ['Alarm', 'Life'])

    def test_blank_title_is_rejected(self):
        self.client.post(reverse('add_todo'), {'title': '   '})
        self.assertEqual(TODO.objects.count(), 0)

    def test_edit_toggle_delete(self):
        todo = TODO.objects.create(user=self.user, title='Old')
        self.client.post(reverse('edit_todo', args=[todo.pk]), {'title': 'New', 'priority': 'low'})
        todo.refresh_from_db()
        self.assertEqual((todo.title, todo.priority), ('New', 'low'))

        self.client.post(reverse('toggle_todo', args=[todo.pk]))
        todo.refresh_from_db()
        self.assertTrue(todo.completed)

        self.client.post(reverse('delete_todo', args=[todo.pk]))
        self.assertEqual(TODO.objects.count(), 0)

    def test_actions_require_post(self):
        todo = TODO.objects.create(user=self.user, title='Keep me')
        response = self.client.get(reverse('delete_todo', args=[todo.pk]))
        self.assertEqual(response.status_code, 405)
        self.assertEqual(TODO.objects.count(), 1)

    def test_redirect_ignores_external_next(self):
        response = self.client.post(reverse('add_todo'), {'title': 'x', 'next': 'https://evil.example/'})
        self.assertRedirects(response, reverse('Todo_lists'))

    def test_views_and_filters(self):
        tag = Tag.objects.create(user=self.user, name='Work')
        today = TODO.objects.create(user=self.user, title='Today task', date=self.today)
        later = TODO.objects.create(user=self.user, title='Later task', date=self.today + timedelta(days=3))
        old = TODO.objects.create(user=self.user, title='Late task', date=self.today - timedelta(days=2))
        done = TODO.objects.create(user=self.user, title='Done task', completed=True)
        today.tags.add(tag)

        def titles(query):
            response = self.client.get(reverse('Todo_lists'), query)
            return [t.title for t in response.context['tasks']]

        self.assertEqual(set(titles({})), {'Today task', 'Later task', 'Late task', 'Done task'})
        self.assertEqual(titles({'view': 'today'}), ['Today task'])
        self.assertEqual(titles({'view': 'upcoming'}), ['Later task'])
        self.assertEqual(titles({'view': 'done'}), ['Done task'])
        self.assertEqual(titles({'tag': 'Work'}), ['Today task'])
        self.assertEqual(titles({'q': 'late'}), ['Late task', 'Later task'])
        self.assertEqual(titles({'date': later.date.isoformat()}), ['Later task'])
        self.assertTrue(old.is_overdue)
        self.assertFalse(done.is_overdue)

    def test_stats(self):
        TODO.objects.create(user=self.user, title='a', date=self.today)
        TODO.objects.create(user=self.user, title='b', date=self.today + timedelta(days=1))
        TODO.objects.create(user=self.user, title='c', date=self.today - timedelta(days=1))
        TODO.objects.create(user=self.user, title='d', completed=True)
        stats = self.client.get(reverse('Todo_lists')).context['stats']
        self.assertEqual(
            (stats['total'], stats['done'], stats['today'], stats['upcoming'], stats['delayed'], stats['active']),
            (4, 1, 1, 1, 1, 3),
        )
        self.assertEqual(stats['percent'], 25)

    def test_lists(self):
        response = self.client.post(reverse('add_list'), {'name': 'Gym'})
        todo_list = TodoList.objects.get(user=self.user)
        self.assertRedirects(response, f'/?list={todo_list.pk}')
        todo = TODO.objects.create(user=self.user, title='Squats', todo_list=todo_list)
        TODO.objects.create(user=self.user, title='Other')
        response = self.client.get(reverse('Todo_lists'), {'list': todo_list.pk})
        self.assertEqual([t.title for t in response.context['tasks']], ['Squats'])
        self.client.post(reverse('delete_list', args=[todo_list.pk]))
        todo.refresh_from_db()
        self.assertIsNone(todo.todo_list)

    def test_notes_and_clear_completed(self):
        self.client.post(reverse('add_note'), {'title': 'Idea', 'body': 'Line 1', 'color': 'pink'})
        note = Note.objects.get()
        self.assertEqual(note.color, 'pink')
        self.client.post(reverse('delete_note', args=[note.pk]))
        self.assertEqual(Note.objects.count(), 0)

        TODO.objects.create(user=self.user, title='done', completed=True)
        TODO.objects.create(user=self.user, title='open')
        self.client.post(reverse('clear_completed'))
        self.assertEqual(list(TODO.objects.values_list('title', flat=True)), ['open'])

    def test_calendar_month_navigation(self):
        response = self.client.get(reverse('Todo_lists'), {'month': '2026-12'})
        cal = response.context['calendar']
        self.assertEqual((cal['year'], cal['month_name']), (2026, 'Dec'))
        self.assertIn('month=2027-01', cal['next_url'])
        self.assertIn('month=2026-11', cal['prev_url'])
        bad = self.client.get(reverse('Todo_lists'), {'month': 'nonsense', 'date': 'nope', 'list': 'x'})
        self.assertEqual(bad.status_code, 200)


class AccountTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.alice = User.objects.create_user('alice', password='pw-12345-x')
        self.bob = User.objects.create_user('bob', password='pw-12345-x')

    def test_login_required(self):
        for name in ('Todo_lists',):
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('login')}?next={reverse(name)}")
        response = self.client.post(reverse('add_todo'), {'title': 'x'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TODO.objects.count(), 0)

    def test_users_only_see_their_own_data(self):
        mine = TODO.objects.create(user=self.alice, title='Alice task')
        TODO.objects.create(user=self.bob, title='Bob task')
        Note.objects.create(user=self.bob, title='Bob note')
        TodoList.objects.create(user=self.bob, name='Bob list')
        Tag.objects.create(user=self.bob, name='bobtag')

        self.client.force_login(self.alice)
        response = self.client.get(reverse('Todo_lists'))
        self.assertEqual([t.title for t in response.context['tasks']], ['Alice task'])
        self.assertEqual(list(response.context['notes']), [])
        self.assertEqual(response.context['lists'], [])
        self.assertEqual(response.context['tags'], [])
        self.assertEqual(response.context['stats']['total'], 1)
        self.assertContains(response, mine.title)
        self.assertNotContains(response, 'Bob')

    def test_cannot_touch_other_users_data(self):
        bobs = TODO.objects.create(user=self.bob, title='Bob task')
        bobs_list = TodoList.objects.create(user=self.bob, name='Bob list')
        bobs_note = Note.objects.create(user=self.bob, title='Bob note')
        self.client.force_login(self.alice)

        self.assertEqual(self.client.post(reverse('toggle_todo', args=[bobs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('edit_todo', args=[bobs.pk]), {'title': 'hacked'}).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete_todo', args=[bobs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete_list', args=[bobs_list.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('delete_note', args=[bobs_note.pk])).status_code, 404)
        bobs.refresh_from_db()
        self.assertEqual((bobs.title, bobs.completed), ('Bob task', False))

        # Another user's list id is ignored when adding a task.
        self.client.post(reverse('add_todo'), {'title': 'Mine', 'todo_list': bobs_list.pk})
        self.assertIsNone(TODO.objects.get(title='Mine').todo_list)

        self.client.post(reverse('clear_completed'))
        self.assertTrue(TODO.objects.filter(pk=bobs.pk).exists())

    def test_same_tag_and_list_names_allowed_for_different_users(self):
        for user in (self.alice, self.bob):
            self.client.force_login(user)
            self.client.post(reverse('add_list'), {'name': 'Life'})
            self.client.post(reverse('add_todo'), {'title': 't', 'tags': 'Work'})
        self.assertEqual(TodoList.objects.filter(name='Life').count(), 2)
        self.assertEqual(Tag.objects.filter(name='Work').count(), 2)

    def test_register_logs_in_and_claims_legacy_data(self):
        legacy = TODO.objects.create(title='Old task')
        old_list = TodoList.objects.create(name='Old list')
        response = self.client.post(reverse('register'), {
            'username': 'newbie', 'first_name': 'Nia',
            'password1': 'a-Strong-pass-935', 'password2': 'a-Strong-pass-935',
        })
        self.assertRedirects(response, reverse('Todo_lists'))
        user = get_user_model().objects.get(username='newbie')
        legacy.refresh_from_db()
        old_list.refresh_from_db()
        self.assertEqual((legacy.user, old_list.user), (user, user))
        page = self.client.get(reverse('Todo_lists'))
        self.assertContains(page, 'Nia')
        self.assertContains(page, 'Old task')

    def test_only_first_account_claims_legacy_data(self):
        legacy = TODO.objects.create(title='Old task')
        self.client.post(reverse('login'), {'username': 'alice', 'password': 'pw-12345-x'})
        legacy.refresh_from_db()
        self.assertEqual(legacy.user, self.alice)
        self.client.post(reverse('logout'))
        self.client.post(reverse('login'), {'username': 'bob', 'password': 'pw-12345-x'})
        legacy.refresh_from_db()
        self.assertEqual(legacy.user, self.alice)

    def test_register_validation(self):
        response = self.client.post(reverse('register'), {
            'username': 'alice', 'password1': 'a-Strong-pass-935', 'password2': 'different',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(get_user_model().objects.filter(username='alice').count(), 1)

    def test_login_and_logout(self):
        response = self.client.post(reverse('login'), {'username': 'alice', 'password': 'pw-12345-x'})
        self.assertRedirects(response, reverse('Todo_lists'))
        self.assertEqual(self.client.get(reverse('Todo_lists')).status_code, 200)
        self.client.post(reverse('logout'))
        self.assertEqual(self.client.get(reverse('Todo_lists')).status_code, 302)
        bad = self.client.post(reverse('login'), {'username': 'alice', 'password': 'nope'})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, 'Please enter a correct username')
