# Interface Contracts: Servicios Externos (`tools_ext.py`)

**Feature**: `specs/003-servicios-telegram-e2e` | **Date**: 2026-12-02

## 1. `tipo_de_cambio`

```python
def tipo_de_cambio(moneda_destino: str = "PEN") -> str:
```

- **Propósito**: Consultar la tasa de cambio vigente desde `USD` hacia `moneda_destino` (por defecto `"PEN"`) usando `https://open.er-api.com/v6/latest/USD`.
- **Compatibilidad constitucional**: Acepta llamadas sin argumentos (`tipo_de_cambio()`) cumpliendo la Regla 4 de la Constitución y llamadas con parámetro (`tipo_de_cambio("PEN")` o `tipo_de_cambio(moneda_destino="EUR")`).
- **Comportamiento obligatorio**:
  1. Normaliza `moneda_destino` (`strip().upper()`). Si es vacía o inválida (`not isinstance(moneda_destino, str)` o cadena vacía), retorna un mensaje amigable en español sin realizar petición HTTP.
  2. Verifica la caché en memoria (`_CACHE_TASA`); si existe un valor vigente dentro del TTL configurado, lo reutiliza sin llamar a `requests.get`.
  3. Cuando no hay caché vigente, ejecuta `requests.get("https://open.er-api.com/v6/latest/USD", timeout=5)`.
  4. Valida respuesta HTTP (`raise_for_status()`), estructura JSON (`rates` dict) y presencia de `moneda_destino` con valor numérico positivo.
  5. Guarda en caché en memoria `(tasa, timestamp)` y retorna un `str` en español indicando la tasa vigente (`1 USD = X <MONEDA>`) y su carácter referencial.
  6. Captura `requests.Timeout`, `requests.RequestException`, `ValueError`, `KeyError`, `TypeError` y cualquier otra excepción sin propagar errores, retornando siempre un `str` claro en español.

---

## 2. `enviar_correo`

```python
def enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str:
```

- **Propósito**: Enviar correos electrónicos transaccionales mediante SMTP `STARTTLS` usando credenciales exclusivas de `.env`.
- **Variables de entorno (`.env`)**:
  - `SMTP_HOST`: servidor SMTP (por ejemplo `smtp.gmail.com`).
  - `SMTP_PORT`: puerto `STARTTLS` (por ejemplo `587`).
  - `SMTP_USER`: cuenta remitente SMTP.
  - `SMTP_PASSWORD`: contraseña o contraseña de aplicación SMTP (nunca registrada en logs ni retornos).
  - `ENVIAR_CORREO_REAL`: si vale `"0"`, desactiva toda conexión SMTP real (modo seguro para Colab y pruebas).
- **Comportamiento obligatorio**:
  1. Valida `destinatario` mediante expresión regular de correo electrónico válido y verifica que `asunto` y `cuerpo` sean cadenas no vacías. Ante invalidez, retorna mensaje descriptivo `str` sin abrir conexión.
  2. Si `os.getenv("ENVIAR_CORREO_REAL", "1").strip() == "0"`, registra en log (sin secretos ni contenido sensible innecesario) que el envío está en modo simulación y retorna un `str` confirmando el envío simulado a `destinatario`.
  3. Verifica que `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER` y `SMTP_PASSWORD` estén definidos y `SMTP_PORT` sea convertible a entero válido; si falta alguno, retorna mensaje claro `str` sin exponer claves.
  4. Construye `EmailMessage` con codificación UTF-8, remitente `SMTP_USER`, destinatario `destinatario`, asunto y cuerpo.
  5. Conecta mediante `smtplib.SMTP(host, port, timeout=10)`, ejecuta `ehlo()`, `starttls()`, `login(user, password)` y `send_message(msg)` dentro de un bloque `with`.
  6. Captura `smtplib.SMTPException`, `OSError`, `ValueError` y cualquier excepción inesperada; registra el fallo en logs **sin incluir `SMTP_PASSWORD`** y retorna siempre un `str` claro y amigable en español.
