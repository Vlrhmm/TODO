from django.urls import path
from .views import Todo_lists


urlpatterns = [
    path('', Todo_lists, name='Todo_lists'),

]
