import os
import pymysql
pymysql.install_as_MySQLdb()
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')

SECRET_KEY = os.getenv('SECRET_KEY')

# DEBUG apagado por defecto: nunca debe quedar encendido por olvido, porque
# expone tracebacks y variables locales (incluidas credenciales) al visitante.
# Para desarrollo local se enciende de forma explícita con DEBUG=True en el .env.
DEBUG = os.getenv('DEBUG', 'False') == 'True'

ALLOWED_HOSTS = [h for h in os.getenv('ALLOWED_HOSTS', '').split(',') if h]

# Vercel inyecta el dominio del despliegue en estas variables. Con DEBUG=False y
# ALLOWED_HOSTS vacío, Django respondería DisallowedHost (400); agregarlas deja
# el sitio servible sin depender de configurar el dominio a mano.
for _host_vercel in (os.getenv('VERCEL_URL'), os.getenv('VERCEL_PROJECT_PRODUCTION_URL')):
    if _host_vercel and _host_vercel not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(_host_vercel)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    "cuentas", #Aplicaciones instaladas incluir con comillas dobles para diferenciar de dependencias
    "flota",       
    "insumos",      
    "mantencion",
    "horometros",
    "arriendos",
    "auditoria.apps.AuditoriaConfig",
]

AUTH_USER_MODEL = 'cuentas.Usuario'

LOGIN_URL = 'cuentas:login'
LOGIN_REDIRECT_URL = 'cuentas:home'
LOGOUT_REDIRECT_URL = 'cuentas:login'
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24

# Segundo paso de verificación tras el login. Es demostrativo: no envía nada,
# el código se muestra en pantalla. Se apaga con SEGUNDO_FACTOR_DEMO=False.
SEGUNDO_FACTOR_DEMO = os.getenv('SEGUNDO_FACTOR_DEMO', 'True') == 'True'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.auth.middleware.LoginRequiredMiddleware',
    'cuentas.middleware.VerificacionPendienteMiddleware',
    'cuentas.middleware.SegundoFactorMiddleware',
    'auditoria.middleware.UsuarioActualMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'vilas_motor.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'vilas_motor.wsgi.application'


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases

if os.getenv('DB_ENGINE', 'mysql').lower() == 'sqlite':
    # Opción local sin servidor MySQL. Producción sigue usando MySQL por defecto.
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / os.getenv('DB_NAME', 'db.sqlite3'),
        }
    }
else:
    # Opciones comunes del conector MySQL (PyMySQL mediante install_as_MySQLdb).
    opciones_mysql = {
        'charset': 'utf8mb4',
        'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
    }

    # Railway y otros proveedores exigen TLS cuando se conecta por su endpoint
    # público (proxy TCP). Se activa explícitamente con DB_SSL=True para no
    # romper conexiones internas que no usan cifrado.
    if os.getenv('DB_SSL', 'False') == 'True':
        opciones_mysql['ssl'] = {'verify_mode': False}

    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': os.getenv('DB_NAME'),
            'USER': os.getenv('DB_USER'),
            'PASSWORD': os.getenv('DB_PASSWORD'),
            'HOST': os.getenv('DB_HOST'),
            'PORT': os.getenv('DB_PORT', '3306'),
            'OPTIONS': opciones_mysql,
        }
    }


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 12},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

#Time config 
LANGUAGE_CODE = 'es-cl'

TIME_ZONE = 'America/Santiago'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)

STATIC_URL = '/static/'

STATICFILES_DIRS = [BASE_DIR / 'static']

# Archivos subidos por el usuario (FileField)

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Default primary key field type

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# Seguridad (estándar de codificación segura, sección 6 del informe)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_AGE = 60 * 60 * 8          # la sesión caduca a las 8 horas
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'

# Correo saliente, por orden de preferencia: API HTTP de Brevo (sirve en Vercel,
# que bloquea SMTP), Gmail por SMTP, y consola cuando no hay credenciales.
BREVO_API_KEY = os.getenv('BREVO_API_KEY', '')
BREVO_REMITENTE = os.getenv('BREVO_REMITENTE', 'franciscojavier.inst@gmail.com')
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')

if BREVO_API_KEY:
    EMAIL_BACKEND = 'cuentas.email_backends.BrevoEmailBackend'
    DEFAULT_FROM_EMAIL = f'Vilas Motor <{BREVO_REMITENTE}>'
elif EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
    EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
    # El 465 cifra desde el saludo; el 587 negocia el cifrado con STARTTLS.
    EMAIL_USE_SSL = EMAIL_PORT == 465
    EMAIL_USE_TLS = EMAIL_PORT == 587
    EMAIL_TIMEOUT = 10
    DEFAULT_FROM_EMAIL = f'Vilas Motor <{EMAIL_HOST_USER}>'
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    DEFAULT_FROM_EMAIL = 'Vilas Motor <no-reply@vilasmotor.cl>'

if not DEBUG:
    # En producción: solo HTTPS y cookies marcadas como seguras
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    # Vercel termina el TLS en su borde y reenvía por HTTP interno, avisando el
    # esquema original en la cabecera. Sin esto, SECURE_SSL_REDIRECT no reconoce
    # la petición como segura y provoca un bucle de redirecciones.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# WhiteNoise para archivos estáticos en producción. Desde Django 5.1 el ajuste
# STATICFILES_STORAGE ya no existe y se configura con STORAGES. Se usa la versión
# sin manifiesto porque staticfiles/ se versiona en el repo sin staticfiles.json.
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Bloqueo de inicio de sesión por fuerza bruta: tras LOGIN_MAX_INTENTOS fallos
# seguidos para un mismo correo, el ingreso queda bloqueado LOGIN_BLOQUEO_SEGUNDOS.
LOGIN_MAX_INTENTOS = int(os.getenv('LOGIN_MAX_INTENTOS', '5'))
LOGIN_BLOQUEO_SEGUNDOS = int(os.getenv('LOGIN_BLOQUEO_SEGUNDOS', str(15 * 60)))

# Margen antes del vencimiento en que una mantención pasa a "por vencer". Cada
# equipo usa el de su unidad: 100 horas de uso para los que llevan horómetro y
# 1.000 km para los que se miden por kilometraje (100 km es menos de un día de
# ruta para un camión, así que el aviso llegaba tarde).
UMBRAL_ALERTA_HORAS = int(os.getenv('UMBRAL_ALERTA_HORAS', '100'))
UMBRAL_ALERTA_KM = int(os.getenv('UMBRAL_ALERTA_KM', '1000'))
