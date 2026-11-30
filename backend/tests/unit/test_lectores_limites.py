"""FUN-005: topes de filas y columnas al leer CSV/XLSX (además del límite de bytes comprimidos)."""
import io

import pytest

from app.core.errores import ErrorAPI
from app.modules.inicializacion import lectores

CSV = "fecha_local,sku_externo,unidades_vendidas\n" + "".join(f"2022-09-0{i},PAN,{i}\n" for i in range(1, 5))


def test_csv_dentro_del_tope_se_lee(monkeypatch):
    monkeypatch.setattr(lectores, "MAX_FILAS_POR_HOJA", 4)
    hoja = lectores.leer_csv("ventas", "ventas.csv", CSV.encode())
    assert len(hoja.filas) == 4


def test_csv_que_supera_el_tope_de_filas(monkeypatch):
    monkeypatch.setattr(lectores, "MAX_FILAS_POR_HOJA", 3)
    with pytest.raises(ErrorAPI) as error:
        lectores.leer_csv("ventas", "ventas.csv", CSV.encode())
    assert error.value.status_code == 413 and error.value.codigo == "ARCHIVO_DEMASIADO_GRANDE"


def test_columnas_de_mas_con_datos_se_rechazan(monkeypatch):
    monkeypatch.setattr(lectores, "MAX_COLUMNAS", 3)
    with pytest.raises(ErrorAPI) as error:
        lectores.leer_csv("ventas", "ventas.csv", b"fecha_local,sku_externo,unidades_vendidas,extra\n2022-09-01,PAN,1,x\n")
    assert error.value.codigo == "ARCHIVO_DEMASIADO_GRANDE"


def test_xlsx_con_filas_de_mas(monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "ventas"
    hoja.append(["fecha_local", "sku_externo", "unidades_vendidas"])
    for i in range(1, 6):
        hoja.append([f"2022-09-0{i}", "PAN", i])
    datos = io.BytesIO(); libro.save(datos)
    monkeypatch.setattr(lectores, "MAX_FILAS_POR_HOJA", 4)
    with pytest.raises(ErrorAPI) as error:
        lectores.leer_libro_xlsx("ventas.xlsx", datos.getvalue(), ("ventas",))
    assert error.value.codigo == "ARCHIVO_DEMASIADO_GRANDE"
