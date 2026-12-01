# Guía de desarrollo — Guiones del E2E de integración tienda

**Carpeta:** `scripts/e2e_tienda`. **Responsable:** Max Rojas (Tienda), con la coordinación de Axel Cueva.

Guiones que ejecuta [`scripts/e2e-tienda.py`](../e2e-tienda.py). No se ejecutan solos:

| Archivo | Dónde corre | Qué hace |
|---|---|---|
| `semilla.py` | Contenedor de FoodSave del E2E | Crea un administrador, 2 productos y lotes **sintéticos**, precios y fichas, y ejecuta un ciclo del outbox. Se niega a correr si `DATABASE_URL` no es la base temporal del E2E. |
| `compra.py` | Contenedor de la tienda en modo `api` | Recorre catálogo, cotización, pago aprobado, repetición, pago denegado y tope público contra FoodSave real. Payme es el *fake* de `tienda/backend/tests/test_payme.py`. |
| `fallos.py` | ídem | INT-001, INT-002, INT-005, INT-008 e INT-010. |

Reglas:
- Nunca apuntar a la instalación habitual ni usar credenciales reales.
- Los tokens se generan al vuelo y mueren con el entorno.
- No sustituye la verificación con Payme de preproducción real (SEC-002), que necesita credenciales sandbox.
