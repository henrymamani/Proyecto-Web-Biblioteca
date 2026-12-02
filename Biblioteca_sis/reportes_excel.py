"""Construye el libro Excel de reportes de Biblioteca SIS-INF."""

from decimal import Decimal
from io import BytesIO
from math import ceil

from django.db.models import Avg, Count, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.properties import PageSetupProperties
from openpyxl.worksheet.table import Table, TableStyleInfo

from catalogo.models import Resena
from prestamos.models import Multa, Prestamo


NAVY = '14244A'
BLUE = '315D9D'
INK = '20314F'
MUTED = '687792'
LINE = 'D9E1EF'
PALE_BLUE = 'EFF4FB'
PALE_RED = 'FCEDEF'
PALE_GREEN = 'EAF5F0'
WHITE = 'FFFFFF'
RED = 'A9283D'
GREEN = '25745F'
FONT_NAME = 'Arial'
MESES_CORTOS = ('Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic')

FILL_NAVY = PatternFill('solid', fgColor=NAVY)
FILL_BLUE = PatternFill('solid', fgColor=BLUE)
FILL_PALE_BLUE = PatternFill('solid', fgColor=PALE_BLUE)
FILL_PALE_RED = PatternFill('solid', fgColor=PALE_RED)
FILL_PALE_GREEN = PatternFill('solid', fgColor=PALE_GREEN)
BOTTOM_RULE = Border(bottom=Side(style='thin', color=LINE))

XLSX_MIME_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _periodo_texto(fecha_inicio, fecha_fin):
    if fecha_inicio and fecha_fin:
        return f'Del {fecha_inicio:%d/%m/%Y} al {fecha_fin:%d/%m/%Y}'
    if fecha_inicio:
        return f'Desde {fecha_inicio:%d/%m/%Y}'
    if fecha_fin:
        return f'Hasta {fecha_fin:%d/%m/%Y}'
    return 'Histórico completo'


def _estilizar_titulo(hoja, titulo, periodo, fecha_corte, ultima_columna):
    hoja.sheet_view.showGridLines = False
    hoja.sheet_view.zoomScale = 90
    hoja['A1'] = titulo
    hoja['A1'].font = Font(name=FONT_NAME, size=16, bold=True, color=NAVY)
    hoja['A2'] = 'Biblioteca SIS-INF'
    hoja['A2'].font = Font(name=FONT_NAME, size=9, bold=True, color=BLUE)
    hoja['A3'] = f'Periodo: {periodo}'
    hoja['A3'].font = Font(name=FONT_NAME, size=9, italic=True, color=MUTED)
    hoja['D3'] = 'Generado el'
    hoja['D3'].font = Font(name=FONT_NAME, size=9, color=MUTED)
    hoja['E3'] = fecha_corte
    hoja['E3'].number_format = 'DD/MM/YYYY'
    hoja['E3'].font = Font(name=FONT_NAME, size=9, bold=True, color=INK)
    hoja.row_dimensions[1].height = 25
    hoja.row_dimensions[2].height = 17
    hoja.row_dimensions[3].height = 18

    for columna in range(1, ultima_columna + 1):
        celda = hoja.cell(row=1, column=columna)
        celda.border = Border(bottom=Side(style='medium', color=BLUE))
    hoja.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True, autoPageBreaks=False)
    hoja.page_setup.orientation = hoja.ORIENTATION_LANDSCAPE
    hoja.page_setup.paperSize = hoja.PAPERSIZE_A4
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    hoja.page_margins = PageMargins(
        left=0.25, right=0.25, top=0.45, bottom=0.45, header=0.2, footer=0.2,
    )
    hoja.print_options.horizontalCentered = True
    hoja.oddFooter.left.text = 'Biblioteca SIS-INF'
    hoja.oddFooter.left.size = 8
    hoja.oddFooter.left.color = MUTED
    hoja.oddFooter.right.text = 'Página &[Page] de &N'
    hoja.oddFooter.right.size = 8
    hoja.oddFooter.right.color = MUTED


def _seccion(hoja, fila, columna_inicio, columna_fin, titulo):
    for columna in range(columna_inicio, columna_fin + 1):
        celda = hoja.cell(row=fila, column=columna)
        celda.fill = FILL_NAVY
        celda.border = Border(bottom=Side(style='thin', color=WHITE))
    celda = hoja.cell(row=fila, column=columna_inicio)
    celda.value = titulo
    celda.font = Font(name=FONT_NAME, size=9, bold=True, color=WHITE)
    celda.alignment = Alignment(vertical='center')
    hoja.row_dimensions[fila].height = 20


def _escribir(celda, valor, *, alineacion=None, formato=None, envolver=False):
    celda.value = valor
    if isinstance(valor, str):
        # Fuerza texto literal para que valores ingresados por usuarios no se interpreten como fórmulas.
        celda.data_type = 's'
    celda.font = Font(name=FONT_NAME, size=9, color=INK)
    celda.alignment = Alignment(
        horizontal=alineacion or ('right' if isinstance(valor, (int, float, Decimal)) else 'left'),
        vertical='center',
        wrap_text=envolver,
    )
    if formato:
        celda.number_format = formato
    return celda


def _cabecera_tabla(hoja, fila, etiquetas, columna_inicio=1):
    for columna, etiqueta in enumerate(etiquetas, start=columna_inicio):
        celda = hoja.cell(row=fila, column=columna)
        celda.value = etiqueta
        celda.font = Font(name=FONT_NAME, size=9, bold=True, color=WHITE)
        celda.fill = FILL_BLUE
        celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        celda.border = Border(bottom=Side(style='thin', color=WHITE))
    hoja.row_dimensions[fila].height = 30


def _cuerpo_tabla(hoja, fila_inicio, registros, tabla_nombre, ultima_columna, formatos=None,
                  columnas_envueltas=(), columna_estado=None,
                  mensaje_vacio='Sin registros para el periodo indicado.'):
    formatos = formatos or {}
    for indice_fila, registro in enumerate(registros):
        fila = fila_inicio + indice_fila
        for columna, valor in enumerate(registro, start=1):
            formato = formatos.get(columna)
            envolver = columna in columnas_envueltas
            celda = _escribir(
                hoja.cell(row=fila, column=columna),
                valor,
                alineacion='center' if formato == 'date' else None,
                formato='DD/MM/YYYY' if formato == 'date' else ('"Bs. " #,##0.00' if formato == 'money' else None),
                envolver=envolver,
            )
            celda.border = BOTTOM_RULE
            if columna == columna_estado:
                estado = str(valor).lower()
                if estado == 'vencido':
                    celda.fill = FILL_PALE_RED
                    celda.font = Font(name=FONT_NAME, size=9, bold=True, color=RED)
                elif estado == 'devuelto':
                    celda.fill = FILL_PALE_GREEN
                    celda.font = Font(name=FONT_NAME, size=9, bold=True, color=GREEN)
                elif estado == 'activo':
                    celda.fill = FILL_PALE_BLUE
                    celda.font = Font(name=FONT_NAME, size=9, bold=True, color=BLUE)
        lineas_por_celda = []
        for columna in columnas_envueltas:
            ancho = hoja.column_dimensions[_columna_letra(columna)].width or 12
            texto = str(registro[columna - 1] or '')
            capacidad = max(12, int(ancho * 1.1))
            lineas_por_celda.append(sum(max(1, ceil(len(linea) / capacidad)) for linea in texto.splitlines()))
        hoja.row_dimensions[fila].height = min(60, max(24, max(lineas_por_celda or [1]) * 12))

    if registros:
        fin = fila_inicio + len(registros) - 1
        referencia = f'A{fila_inicio - 1}:{_columna_letra(ultima_columna)}{fin}'
        tabla = Table(displayName=tabla_nombre, ref=referencia)
        tabla.tableStyleInfo = TableStyleInfo(
            name='TableStyleMedium2',
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        hoja.add_table(tabla)
        return fin

    fin = fila_inicio
    celda = hoja.cell(row=fila_inicio, column=1)
    _escribir(celda, mensaje_vacio, envolver=True)
    celda.font = Font(name=FONT_NAME, size=9, italic=True, color=MUTED)
    celda.fill = FILL_PALE_BLUE
    celda.border = BOTTOM_RULE
    hoja.row_dimensions[fila_inicio].height = 22
    return fin


def _columna_letra(numero):
    letras = ''
    while numero:
        numero, resto = divmod(numero - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _configurar_impresion(hoja, ultima_columna, ultima_fila, *, filas_repetidas=None, una_pagina=False):
    hoja.print_area = f'A1:{_columna_letra(ultima_columna)}{ultima_fila}'
    if filas_repetidas:
        hoja.print_title_rows = filas_repetidas
    if una_pagina:
        hoja.page_setup.fitToHeight = 1


def _crear_hoja_general(libro, periodo, fecha_corte, resumen, perfiles, meses, resenas):
    hoja = libro.create_sheet('General')
    hoja.sheet_properties.tabColor = NAVY
    _estilizar_titulo(hoja, 'Reporte general de biblioteca', periodo, fecha_corte, 8)

    anchos = {'A': 31, 'B': 16, 'C': 4, 'D': 27, 'E': 16, 'F': 4, 'G': 20, 'H': 14}
    for columna, ancho in anchos.items():
        hoja.column_dimensions[columna].width = ancho

    _seccion(hoja, 5, 1, 2, 'Indicadores principales')
    _cabecera_tabla(hoja, 6, ['Indicador', 'Resultado'])
    indicadores = [
        ('Préstamos registrados', resumen['total_prestamos'], None),
        ('Activos', resumen['activos'], None),
        ('Devueltos', resumen['devueltos'], None),
        ('Vencidos', resumen['vencidos'], None),
        ('Multas pendientes (saldo actual)', resumen['multas_total'], 'money'),
        ('Préstamos con multa pendiente', resumen['multas_cantidad'], None),
        ('Personas con saldo pendiente', resumen['multas_usuarios'], None),
        ('Opiniones registradas', resenas['total'], None),
        ('Promedio de calificación (sobre 5)', resenas['promedio'], 'rating'),
    ]
    for indice, (etiqueta, valor, tipo) in enumerate(indicadores, start=7):
        _escribir(hoja.cell(row=indice, column=1), etiqueta)
        valor_visible = valor if valor is not None else ('Sin opiniones' if tipo == 'rating' else 0)
        celda = _escribir(hoja.cell(row=indice, column=2), valor_visible, alineacion='right')
        if tipo == 'money':
            celda.number_format = '"Bs. " #,##0.00'
        elif tipo == 'rating':
            celda.number_format = '0.0'
        celda.border = BOTTOM_RULE
        hoja.cell(row=indice, column=1).border = BOTTOM_RULE
        hoja.row_dimensions[indice].height = 21

    _seccion(hoja, 5, 4, 5, 'Estado de préstamos')
    _cabecera_tabla(hoja, 6, ['Estado', 'Cantidad'], columna_inicio=4)
    for indice, (nombre, total) in enumerate((
        ('Activos', resumen['activos']),
        ('Devueltos', resumen['devueltos']),
        ('Vencidos', resumen['vencidos']),
    ), start=7):
        _escribir(hoja.cell(row=indice, column=4), nombre)
        _escribir(hoja.cell(row=indice, column=5), total, alineacion='right')
        hoja.cell(row=indice, column=4).border = BOTTOM_RULE
        hoja.cell(row=indice, column=5).border = BOTTOM_RULE
        hoja.row_dimensions[indice].height = 21

    _seccion(hoja, 5, 7, 8, 'Préstamos por mes')
    _escribir(hoja['G4'], 'Últimos 12 meses', envolver=True)
    hoja['G4'].font = Font(name=FONT_NAME, size=8, italic=True, color=MUTED)
    _cabecera_tabla(hoja, 6, ['Mes', 'Cantidad'], columna_inicio=7)
    for indice, (etiqueta, total) in enumerate(meses, start=7):
        _escribir(hoja.cell(row=indice, column=7), etiqueta)
        _escribir(hoja.cell(row=indice, column=8), total, alineacion='right')
        hoja.cell(row=indice, column=7).border = BOTTOM_RULE
        hoja.cell(row=indice, column=8).border = BOTTOM_RULE
        hoja.row_dimensions[indice].height = 21
    if not meses:
        _escribir(hoja['G7'], 'Sin préstamos en el periodo.', envolver=True)
        hoja['G7'].font = Font(name=FONT_NAME, size=9, italic=True, color=MUTED)

    _seccion(hoja, 18, 1, 2, 'Préstamos por perfil')
    _cabecera_tabla(hoja, 19, ['Perfil', 'Cantidad'])
    if perfiles:
        for indice, (nombre, total) in enumerate(perfiles, start=20):
            _escribir(hoja.cell(row=indice, column=1), nombre)
            _escribir(hoja.cell(row=indice, column=2), total, alineacion='right')
            hoja.cell(row=indice, column=1).border = BOTTOM_RULE
            hoja.cell(row=indice, column=2).border = BOTTOM_RULE
            hoja.row_dimensions[indice].height = 21
    else:
        _escribir(hoja['A20'], 'Sin préstamos en el periodo.')

    _seccion(hoja, 18, 4, 5, 'Calificaciones del catálogo')
    _cabecera_tabla(hoja, 19, ['Calificación', 'Opiniones'], columna_inicio=4)
    for indice, calificacion in enumerate(range(5, 0, -1), start=20):
        _escribir(hoja.cell(row=indice, column=4), f'{calificacion} de 5')
        _escribir(hoja.cell(row=indice, column=5), resenas['distribucion'].get(calificacion, 0), alineacion='right')
        hoja.cell(row=indice, column=4).border = BOTTOM_RULE
        hoja.cell(row=indice, column=5).border = BOTTOM_RULE
        hoja.row_dimensions[indice].height = 21

    ultima_fila = max(24, 6 + len(meses), 19 + len(perfiles))
    _configurar_impresion(hoja, 8, ultima_fila, una_pagina=True)
    return hoja


def _crear_hoja_prestamos(libro, periodo, fecha_corte, prestamos, totales):
    hoja = libro.create_sheet('Préstamos')
    hoja.sheet_properties.tabColor = BLUE
    _estilizar_titulo(hoja, 'Detalle de préstamos', periodo, fecha_corte, 10)
    anchos = [6, 31, 13, 15, 39, 13, 13, 13, 12, 18]
    for indice, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[_columna_letra(indice)].width = ancho

    _escribir(hoja['A5'], 'Registros', alineacion='center')
    _escribir(hoja['B5'], totales['total'], alineacion='center')
    _escribir(hoja['C5'], 'Activos', alineacion='center')
    _escribir(hoja['D5'], totales['activos'], alineacion='center')
    _escribir(hoja['E5'], 'Devueltos', alineacion='center')
    _escribir(hoja['F5'], totales['devueltos'], alineacion='center')
    _escribir(hoja['G5'], 'Vencidos', alineacion='center')
    _escribir(hoja['H5'], totales['vencidos'], alineacion='center')
    _escribir(hoja['I5'], 'Saldo actual', alineacion='center')
    _escribir(hoja['J5'], totales['multas'], alineacion='right', formato='"Bs. " #,##0.00')
    for celda in hoja[5][:10]:
        celda.fill = FILL_PALE_BLUE
        celda.border = BOTTOM_RULE
        celda.font = Font(name=FONT_NAME, size=9, bold=True, color=BLUE)

    encabezados = [
        'N.º', 'Usuario / correo', 'Perfil', 'Código / ISBN', 'Libro / autor',
        'Fecha de préstamo', 'Fecha límite', 'Fecha de devolución', 'Estado', 'Multa pendiente (Bs.)',
    ]
    _cabecera_tabla(hoja, 6, encabezados)
    registros = []
    for numero, prestamo in enumerate(prestamos.iterator(chunk_size=1000), start=1):
        multa = getattr(prestamo, 'multa', None)
        registros.append((
            numero,
            f"{prestamo.usuario.get_full_name() or prestamo.usuario.username}\n{prestamo.usuario.email or 'Sin correo'}",
            prestamo.usuario.get_tipo_usuario_display(),
            prestamo.libro.isbn or 'Sin código',
            f'{prestamo.libro.titulo}\n{prestamo.libro.autor}',
            prestamo.fecha_prestamo,
            prestamo.fecha_limite,
            prestamo.fecha_devolucion,
            prestamo.get_estado_display(),
            multa.monto if multa and not multa.pagada else 0,
        ))
    ultima_fila = _cuerpo_tabla(
        hoja,
        7,
        registros,
        'TablaPrestamos',
        len(encabezados),
        formatos={6: 'date', 7: 'date', 8: 'date', 10: 'money'},
        columnas_envueltas=(2, 5),
        columna_estado=9,
    )
    hoja.freeze_panes = 'A7'
    _configurar_impresion(hoja, len(encabezados), ultima_fila, filas_repetidas='1:6')
    return hoja


def _crear_hoja_multas(libro, fecha_corte, multas, resumen):
    hoja = libro.create_sheet('Multas')
    hoja.sheet_properties.tabColor = RED
    _estilizar_titulo(hoja, 'Detalle de multas pendientes', f'Saldo actual al {fecha_corte:%d/%m/%Y}', fecha_corte, 10)
    anchos = [6, 31, 13, 39, 13, 13, 12, 18]
    for indice, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[_columna_letra(indice)].width = ancho

    _escribir(hoja['A5'], 'Saldo pendiente total', alineacion='left')
    _escribir(hoja['B5'], resumen['total'], alineacion='right', formato='"Bs. " #,##0.00')
    _escribir(hoja['C5'], 'Préstamos con multa', alineacion='left')
    _escribir(hoja['D5'], resumen['cantidad'], alineacion='right')
    _escribir(hoja['E5'], 'Personas con saldo', alineacion='left')
    _escribir(hoja['F5'], resumen['usuarios'], alineacion='right')
    for celda in hoja[5][:6]:
        celda.fill = FILL_PALE_RED
        celda.border = BOTTOM_RULE
        celda.font = Font(name=FONT_NAME, size=9, bold=True, color=RED)

    encabezados = [
        'N.º', 'Usuario / correo', 'Perfil', 'Libro / autor',
        'Fecha de préstamo', 'Fecha límite', 'Estado del préstamo', 'Saldo pendiente (Bs.)',
    ]
    _cabecera_tabla(hoja, 6, encabezados)
    registros = []
    for numero, multa in enumerate(multas, start=1):
        prestamo = multa.prestamo
        usuario = prestamo.usuario
        registros.append((
            numero,
            f"{usuario.get_full_name() or usuario.username}\n{usuario.email or 'Sin correo'}",
            usuario.get_tipo_usuario_display(),
            f'{prestamo.libro.titulo}\n{prestamo.libro.autor}',
            prestamo.fecha_prestamo,
            prestamo.fecha_limite,
            prestamo.get_estado_display(),
            multa.monto,
        ))
    ultima_fila = _cuerpo_tabla(
        hoja,
        7,
        registros,
        'TablaMultas',
        len(encabezados),
        formatos={5: 'date', 6: 'date', 8: 'money'},
        columnas_envueltas=(2, 4),
        columna_estado=7,
        mensaje_vacio='No hay multas pendientes al corte actual.',
    )
    for fila in range(7, ultima_fila + 1):
        hoja.cell(row=fila, column=8).font = Font(name=FONT_NAME, size=9, bold=True, color=RED)
        hoja.cell(row=fila, column=8).fill = FILL_PALE_RED
    hoja.freeze_panes = 'A7'
    _configurar_impresion(hoja, len(encabezados), ultima_fila, filas_repetidas='1:6')
    return hoja


def _crear_hoja_libros(libro, periodo, fecha_corte, libros_populares, total_prestamos):
    hoja = libro.create_sheet('Libros más solicitados')
    hoja.sheet_properties.tabColor = GREEN
    _estilizar_titulo(hoja, 'Libros más solicitados', periodo, fecha_corte, 6)
    anchos = [8, 38, 30, 22, 17, 20]
    for indice, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[_columna_letra(indice)].width = ancho

    _escribir(hoja['A5'], 'Préstamos analizados', alineacion='left')
    _escribir(hoja['B5'], total_prestamos, alineacion='right')
    _escribir(hoja['D5'], 'Títulos en el ranking', alineacion='left')
    _escribir(hoja['E5'], len(libros_populares), alineacion='right')
    for celda in hoja[5][:5]:
        celda.fill = FILL_PALE_GREEN
        celda.border = BOTTOM_RULE
        celda.font = Font(name=FONT_NAME, size=9, bold=True, color=GREEN)

    encabezados = ['Puesto', 'Libro', 'Autor', 'Código / ISBN', 'Préstamos', '% del total']
    _cabecera_tabla(hoja, 6, encabezados)
    registros = []
    for puesto, item in enumerate(libros_populares, start=1):
        cantidad = item['total']
        participacion = cantidad / total_prestamos if total_prestamos else 0
        registros.append((
            puesto,
            item['libro__titulo'],
            item['libro__autor'],
            item['libro__isbn'] or 'Sin código',
            cantidad,
            participacion,
        ))
    ultima_fila = _cuerpo_tabla(
        hoja,
        7,
        registros,
        'TablaLibrosSolicitados',
        len(encabezados),
        columnas_envueltas=(2, 3, 4),
    )
    for fila in range(7, ultima_fila + 1):
        hoja.cell(row=fila, column=6).number_format = '0.0%'
        hoja.cell(row=fila, column=1).alignment = Alignment(horizontal='center', vertical='center')
    hoja.freeze_panes = 'A7'
    _configurar_impresion(hoja, len(encabezados), ultima_fila, filas_repetidas='1:6', una_pagina=True)
    return hoja


def crear_reporte_excel(fecha_inicio=None, fecha_fin=None):
    """Devuelve el contenido y nombre de archivo de un reporte Excel de cuatro hojas."""
    fecha_corte = timezone.localdate()
    periodo = _periodo_texto(fecha_inicio, fecha_fin)

    prestamos = Prestamo.objects.select_related('usuario', 'libro', 'multa').order_by('-fecha_prestamo', '-pk')
    if fecha_inicio:
        prestamos = prestamos.filter(fecha_prestamo__gte=fecha_inicio)
    if fecha_fin:
        prestamos = prestamos.filter(fecha_prestamo__lte=fecha_fin)

    resumen_prestamos = {
        'total': prestamos.count(),
        'activos': prestamos.filter(estado='activo').count(),
        'devueltos': prestamos.filter(estado='devuelto').count(),
        'vencidos': prestamos.filter(estado='vencido').count(),
    }

    multas = list(
        Multa.objects.filter(pagada=False)
        .select_related('prestamo__usuario', 'prestamo__libro')
        .order_by('-monto', 'prestamo__fecha_prestamo')
    )
    resumen_multas = Multa.objects.filter(pagada=False).aggregate(
        total=Sum('monto'),
        cantidad=Count('id'),
        usuarios=Count('prestamo__usuario', distinct=True),
    )
    resumen_multas = {
        'total': resumen_multas['total'] or 0,
        'cantidad': resumen_multas['cantidad'] or 0,
        'usuarios': resumen_multas['usuarios'] or 0,
    }

    perfiles = list(
        prestamos.values('usuario__tipo_usuario')
        .annotate(total=Count('id'))
        .order_by('-total', 'usuario__tipo_usuario')
    )
    # Usa la etiqueta declarada por el modelo de usuario para los nombres de perfil.
    from django.contrib.auth import get_user_model

    tipos_usuario = dict(get_user_model().TIPO_USUARIO_CHOICES)
    perfiles = [(tipos_usuario.get(item['usuario__tipo_usuario'], item['usuario__tipo_usuario']).title(), item['total']) for item in perfiles]

    meses = list(
        prestamos.annotate(mes=TruncMonth('fecha_prestamo'))
        .values('mes')
        .annotate(total=Count('id'))
        .order_by('-mes')[:12]
    )
    meses.reverse()
    meses = [
        (f"{MESES_CORTOS[item['mes'].month - 1]} {item['mes'].year}", item['total'])
        for item in meses if item['mes']
    ]

    populares = list(
        prestamos.values(
            'libro_id', 'libro__titulo', 'libro__autor', 'libro__isbn',
        )
        .annotate(total=Count('id'))
        .order_by('-total', 'libro__titulo')[:10]
    )

    resenas_en_periodo = Resena.objects.all()
    if fecha_inicio:
        resenas_en_periodo = resenas_en_periodo.filter(creada_en__date__gte=fecha_inicio)
    if fecha_fin:
        resenas_en_periodo = resenas_en_periodo.filter(creada_en__date__lte=fecha_fin)
    resumen_resenas = resenas_en_periodo.aggregate(
        promedio=Avg('calificacion'),
        total=Count('id'),
    )
    distribucion = {
        item['calificacion']: item['total']
        for item in resenas_en_periodo.values('calificacion').annotate(total=Count('id'))
    }

    totales = {
        **resumen_prestamos,
        'multas': resumen_multas['total'],
    }
    general = {
        'total_prestamos': resumen_prestamos['total'],
        'activos': resumen_prestamos['activos'],
        'devueltos': resumen_prestamos['devueltos'],
        'vencidos': resumen_prestamos['vencidos'],
        'multas_total': resumen_multas['total'],
        'multas_cantidad': resumen_multas['cantidad'],
        'multas_usuarios': resumen_multas['usuarios'],
    }
    resenas = {
        'promedio': resumen_resenas['promedio'],
        'total': resumen_resenas['total'],
        'distribucion': distribucion,
    }

    libro = Workbook()
    libro.remove(libro.active)
    libro.properties.creator = 'Biblioteca SIS-INF'
    libro.properties.title = 'Reporte de Biblioteca SIS-INF'
    libro.properties.subject = f'Reporte de biblioteca: {periodo}'
    hoja_general = _crear_hoja_general(libro, periodo, fecha_corte, general, perfiles, meses, resenas)
    hoja_prestamos = _crear_hoja_prestamos(libro, periodo, fecha_corte, prestamos, totales)
    hoja_multas = _crear_hoja_multas(libro, fecha_corte, multas, resumen_multas)
    hoja_libros = _crear_hoja_libros(libro, periodo, fecha_corte, populares, resumen_prestamos['total'])
    libro.active = libro.index(hoja_general)
    hoja_prestamos.sheet_view.showGridLines = False
    hoja_multas.sheet_view.showGridLines = False
    hoja_libros.sheet_view.showGridLines = False

    salida = BytesIO()
    libro.save(salida)
    salida.seek(0)

    sufijo = ''
    if fecha_inicio:
        sufijo += f'_desde_{fecha_inicio:%Y%m%d}'
    if fecha_fin:
        sufijo += f'_hasta_{fecha_fin:%Y%m%d}'
    return salida, f'reporte_biblioteca{sufijo}.xlsx'
