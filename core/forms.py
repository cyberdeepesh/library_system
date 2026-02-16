# core/forms.py
from django.contrib.auth.forms import UserCreationForm
from .models import User

class StudentSignUpForm(UserCreationForm):
    """
    Custom signup form for Students. 
    Inherits from Django's secure UserCreationForm.
    """
    class Meta(UserCreationForm.Meta):
        model = User
        # Define the fields you want the student to fill out
        fields = ('username', 'email', 'first_name', 'last_name', 'phone_number')

    def save(self, commit=True):
        # Pause the save process to attach our custom role
        user = super().save(commit=False)
        user.role = User.RoleChoices.STUDENT
        
        # Save to the database
        if commit:
            user.save()
        return user