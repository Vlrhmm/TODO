from django.contrib import admin

from .models import TODO, Note, Tag, TodoList


@admin.register(TODO)
class TodoAdmin(admin.ModelAdmin):
    list_display = ('title', 'date', 'priority', 'completed', 'todo_list')
    list_filter = ('completed', 'priority', 'todo_list')
    search_fields = ('title',)


admin.site.register(TodoList)
admin.site.register(Tag)
admin.site.register(Note)
