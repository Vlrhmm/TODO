from django.conf import settings
from django.db import models
from django.utils import timezone


def owner_field():
    # Nullable so rows created before accounts existed can be claimed by the first user.
    return models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name='+'
    )


class TodoList(models.Model):
    user = owner_field()
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'name'], name='unique_list_per_user')]

    def __str__(self):
        return self.name


class Tag(models.Model):
    user = owner_field()
    name = models.CharField(max_length=50)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'name'], name='unique_tag_per_user')]

    def __str__(self):
        return self.name


class TODO(models.Model):
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
    ]

    user = owner_field()
    title = models.CharField(max_length=200)
    date = models.DateField(blank=True, null=True)
    time = models.DateTimeField(blank=True, null=True)
    completed = models.BooleanField(default=False)
    priority = models.CharField(max_length=6, choices=PRIORITY_CHOICES, default='medium')
    todo_list = models.ForeignKey(
        TodoList, null=True, blank=True, on_delete=models.SET_NULL, related_name='todos'
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name='todos')

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return bool(self.date and not self.completed and self.date < timezone.localdate())


class Note(models.Model):
    COLOR_CHOICES = [
        ('yellow', 'Yellow'),
        ('lime', 'Lime'),
        ('orange', 'Orange'),
        ('pink', 'Pink'),
    ]

    user = owner_field()
    title = models.CharField(max_length=100)
    body = models.TextField(blank=True)
    color = models.CharField(max_length=10, choices=COLOR_CHOICES, default='yellow')
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
