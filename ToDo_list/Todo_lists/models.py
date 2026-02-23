from django.db import models
from datetime import date
from django.contrib.auth.models import User

# Create your models here.

class TODO(models.Model):
    title = models.CharField(max_length=200)
    date = models.DateField(blank=True, null=True)
    time = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return self.title