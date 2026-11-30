# Configurar el inicio de sesión con Google de la tienda

Tienda del cliente, T02 ([ADR-009](../arquitectura/decisiones/ADR-009-tienda-cliente.md), [ADR-010](../arquitectura/decisiones/ADR-010-tienda-independiente-payme.md)). Sin esta configuración la tienda usa el login simulado.

> **Actualización 30-11-2026 (auditoría ARQ-004):** la tienda es un proyecto aparte en `tienda/` y se publica en `http://localhost:3101`. El mismo ID de cliente se configura en **dos** archivos:
>
> - `tienda/.env`: el frontend de la tienda lo usa para mostrar el botón.
> - `.env` de la raíz: la API de FoodSave lo usa para verificar el token.
>
> Si falta en `tienda/.env`, la tienda sigue con el login simulado aunque FoodSave tenga el ID.

## 1. Crear el ID de cliente en Google Cloud

1. Entrar a <https://console.cloud.google.com/> con la cuenta que administrará la tienda y crear o elegir un proyecto.
2. **APIs y servicios → Pantalla de consentimiento de OAuth** (Google Auth Platform → Branding/Público): tipo **Externo**, nombre «Pastelería Maria Juanita», correo de asistencia y del desarrollador. Mientras la app esté en modo **Prueba**, agregar en **Usuarios de prueba** cada Gmail que vaya a iniciar sesión.
3. **APIs y servicios → Credenciales → Crear credenciales → ID de cliente de OAuth**:
   - Tipo de aplicación: **Aplicación web**.
   - **Orígenes de JavaScript autorizados:** `http://localhost:3101`, que es el origen de la tienda. Si el ID se creó antes de la separación, con `http://localhost:3000`, **hay que agregar `http://localhost:3101`**.
   - No hace falta URI de redireccionamiento: el botón de Google devuelve el token por ventana emergente.
4. Copiar el **ID de cliente** (`…apps.googleusercontent.com`). Es público; **no** se usa el secreto del cliente.

## 2. Configurar FoodSave (verificación del token)

En el `.env` de la raíz (no se sube a Git):

```env
GOOGLE_CLIENT_ID=123456789-abc.apps.googleusercontent.com
```

Opcional: `TIENDA_JWT_SECRET` con una cadena aleatoria larga. Si no se define, se deriva de `JWT_SECRET`.

Recrear la API para que lea el valor:

```powershell
docker compose up -d api
```

La migración `0019_tienda_clientes` se aplica sola con el servicio `migraciones`. CORS ya admite `TIENDA_ORIGIN` (`http://localhost:3101` por defecto).

## 3. Configurar la tienda (botón)

Copiar `tienda/.env.example` a `tienda/.env` (no se sube a Git) y poner el **mismo** ID:

```env
GOOGLE_CLIENT_ID=123456789-abc.apps.googleusercontent.com
```

El ID se incorpora al frontend al compilar, así que hay que reconstruirlo:

```powershell
docker compose -f tienda/compose.yaml up -d --build frontend
```

## 4. Comprobar

Abrir `http://localhost:3101/tienda`, agregar un producto, ir a la canasta y pulsar **Iniciar sesión y confirmar**. Debe aparecer el botón oficial «Continuar con Google» en lugar del aviso «Inicio de sesión simulado». Tras elegir la cuenta, el paso 1 muestra el nombre y el correo reales.

| Mensaje | Causa |
|---|---|
| Aviso «Inicio de sesión simulado» | El frontend de la tienda se compiló sin `GOOGLE_CLIENT_ID`: revisar `tienda/.env` y reconstruir `frontend` de la tienda. |
| `GOOGLE_NO_CONFIGURADO` | La API de FoodSave no recibió `GOOGLE_CLIENT_ID`: revisar el `.env` de la raíz y recrear `api`. |
| Error 400 `origin_mismatch` en la ventana de Google | Falta el origen exacto (`http://localhost:3101`) en la credencial. |
| «Acceso bloqueado: la app no completó la verificación» | La cuenta no está en **Usuarios de prueba**. |
| `GOOGLE_TOKEN_INVALIDO` | El ID de `tienda/.env` y el del `.env` de la raíz no coinciden, o el reloj del equipo está desfasado. |
| `GOOGLE_NO_DISPONIBLE` | El contenedor `api` de FoodSave no pudo descargar las claves públicas de Google (sin internet). |
