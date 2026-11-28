from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Usuario


class RegistroEstudianteForm(UserCreationForm):
    first_name = forms.CharField(label='Nombres', max_length=150)
    last_name = forms.CharField(label='Apellidos', max_length=150)
    email = forms.EmailField(label='Correo institucional')
    ru_ci = forms.RegexField(
        label='Carnet de Identidad',
        regex=r'^\d+$',
        error_messages={'invalid': 'El Carnet de Identidad solo puede contener números.'},
        widget=forms.TextInput(attrs={
            'inputmode': 'numeric',
            'pattern': '[0-9]*',
            'autocomplete': 'off',
        }),
    )

    class Meta:
        model = Usuario
        fields = ('first_name', 'last_name', 'ru_ci', 'email', 'username', 'password1', 'password2')
        labels = {
            'ru_ci': 'Carnet de Identidad',
            'username': 'Usuario',
            'password1': 'Contrasena',
            'password2': 'Confirmar contrasena',
        }

    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.tipo_usuario = 'estudiante'
        if commit:
            usuario.save()
        return usuario
