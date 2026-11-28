from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('catalogo', '0003_etiquetas_y_resenas'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='libro',
            name='etiquetas',
        ),
        migrations.DeleteModel(
            name='Etiqueta',
        ),
    ]
