from django.shortcuts import render
from django.http import HttpResponse
from datetime import date, timedelta
from .models import TODO

def Todo_lists(request):
    todos = TODO.objects.all()  # use 'todos' instead of 'TODO'
    return render(request, 'Todo_lists.html', {
        'todos': todos
    })