from django.db import models


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "کاربر"
        BOT = "bot", "دستیار"

    session_key = models.CharField(max_length=64, db_index=True)
    role = models.CharField(max_length=6, choices=Role.choices)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.role}: {self.text[:40]}"
