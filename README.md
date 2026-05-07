# Sistema de Medicamento Inteligente

Prototipo de sistema de dispensador de medicamentos implementado con el Patrón de Diseño Estado (State Pattern) en Python y Flask.

## 🏗️ Arquitectura

### Backend (Python/Flask)
- **Patrón de Diseño**: State Pattern para manejar los estados del dispensador
- **Framework**: Flask para API REST
- **Estados Implementados**:
  - `EstadoEsperando`: Sistema en modo espera
  - `EstadoProgramado`: Dosis programada
  - `EstadoEntregando`: Proceso de entrega
  - `EstadoAlertaFaltaDosis`: Alerta por falta de medicamento

### Frontend (HTML/CSS/JavaScript)
- **Interfaz**: HTML5 con CSS integrado
- **Comunicación**: Fetch API para interactuar con backend sin recargar
- **Diseño**: Interfaz moderna y responsiva con indicadores visuales de estado

## 🚀 Instalación y Ejecución

### Prerrequisitos
- Python 3.7+
- pip (gestor de paquetes de Python)

### Pasos:

1. **Instalar Flask**:
```bash
pip install flask
```

2. **Iniciar el servidor backend**:
```bash
python app.py
```

3. **Abrir la interfaz web**:
- Abre tu navegador web y visita: `http://localhost:5000`

## 📋 Funcionalidades

### 🎛️ Control del Sistema
- **Programar Dosis**: Establecer hora y medicamento para la dosis
- **Entregar Dosis**: Iniciar proceso de entrega de medicamento
- **Verificar Disponibilidad**: Comprobar estado del medicamento
- **Reabastecer**: Recargar el sistema con medicamento

### 📊 Estados del Sistema
El sistema maneja cuatro estados principales con transiciones automáticas:

1. **Esperando** → **Programado**: Cuando se programa una dosis
2. **Programado** → **Entregando**: Cuando se entrega una dosis
3. **Programado** → **Alerta_Falta_Dosis**: Cuando no hay medicamento disponible
4. **Alerta_Falta_Dosis** → **Esperando**: Cuando se reabastece el sistema
5. **Entregando** → **Esperando**: Después de entregar exitosamente

### 📜 Historial
- Registro automático de todas las acciones
- Timestamps para cada transición de estado
- Visualización en tiempo real del historial

## 🔧 Endpoints de la API

| Método | Endpoint | Descripción |
|--------|----------|-------------|
| GET | `/api/estado` | Obtener estado actual del sistema |
| POST | `/api/programar` | Programar nueva dosis |
| POST | `/api/entregar` | Entregar dosis programada |
| GET | `/api/verificar` | Verificar disponibilidad |
| POST | `/api/reabastecer` | Reabastecer medicamento |
| GET | `/api/historial` | Obtener historial completo |

## 🎨 Características de la Interfaz

- **Indicadores Visuales**: Colores diferentes para cada estado
- **Actualización en Tiempo Real**: Auto-refresh cada 5 segundos
- **Mensajes de Feedback**: Notificaciones de éxito/error
- **Diseño Responsivo**: Adaptable a dispositivos móviles
- **Historial Interactivo**: Scroll con todas las acciones

## 🔄 Flujo de Trabajo Típico

1. **Inicio**: Sistema en estado `Esperando`
2. **Programación**: Usuario programa dosis → `Programado`
3. **Entrega**: Sistema entrega dosis → `Entregando` → `Esperando`
4. **Alerta**: Si no hay medicamento → `Alerta_Falta_Dosis`
5. **Reabastecimiento**: Usuario reabastece → `Esperando`

## 🛠️ Estructura de Archivos

```
Medico_PatronEstado/
├── app.py              # Backend Flask con State Pattern
├── index.html          # Frontend con CSS y JavaScript
└── README.md          # Documentación del proyecto
```

## 🎯 Propósito Educativo

Este prototipo demuestra la implementación práctica del Patrón de Diseño Estado en un contexto real de aplicación médica, mostrando cómo los objetos pueden cambiar su comportamiento cuando su estado interno cambia.

## 🚀 Extensiones Posibles

- Integración con base de datos para persistencia
- Notificaciones por email/SMS
- Interfaz móvil nativa
- Integración con hardware de dispensador real
- Sistema de autenticación de usuarios
- Programación de múltiples dosis
