from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path('login/', views.Login.as_view(), name='login'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('register/', views.register, name='register'),
    path('', views.Todo_lists, name='Todo_lists'),
    path('todo/add/', views.add_todo, name='add_todo'),
    path('todo/<int:pk>/edit/', views.edit_todo, name='edit_todo'),
    path('todo/<int:pk>/toggle/', views.toggle_todo, name='toggle_todo'),
    path('todo/<int:pk>/delete/', views.delete_todo, name='delete_todo'),
    path('todo/clear-completed/', views.clear_completed, name='clear_completed'),
    path('list/add/', views.add_list, name='add_list'),
    path('list/<int:pk>/delete/', views.delete_list, name='delete_list'),
    path('note/add/', views.add_note, name='add_note'),
    path('note/<int:pk>/delete/', views.delete_note, name='delete_note'),
]
