from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from abc import ABC, abstractmethod
from datetime import datetime, date
import threading
import sqlite3
import os
import json

app = Flask(__name__, static_folder='.')
CORS(app)

# Global lock for atomic state transitions
_lock = threading.Lock()
DB_PATH = os.path.join(os.path.dirname(__file__), 'historial.db')


# ==============================================================================
#  DATABASE — SQLite persistence
# ==============================================================================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS tomas (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            fecha       TEXT NOT NULL,
            hora        TEXT NOT NULL,
            medicamento TEXT NOT NULL,
            resultado   TEXT NOT NULL,   -- "Entregado" | "Omitido"
            timestamp   TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()


def registrar_toma(medicamento: str, hora_programada: str, resultado: str):
    """Saves a delivered or skipped dose to SQLite."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now()
    c.execute(
        'INSERT INTO tomas (fecha, hora, medicamento, resultado, timestamp) VALUES (?,?,?,?,?)',
        (now.strftime('%Y-%m-%d'), hora_programada, medicamento, resultado, now.isoformat())
    )
    conn.commit()
    conn.close()


def obtener_historial_db(limit=50):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('SELECT * FROM tomas ORDER BY id DESC LIMIT ?', (limit,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


# ==============================================================================
#  ABSTRACT STATE (PATRÓN DE ESTADO - INTERFAZ)
# ==============================================================================
# PATRÓN DE ESTADO: Esta clase abstracta define la interfaz que deben implementar
#    todos los estados del dispensador. Cada acción (programar_dosis, entregar_dosis, etc.)
#    se comportará diferente según el estado actual del dispensador.
# 
#    Ventaja: El comportamiento cambia sin modificar el contexto (DispensadorMedicamento).
class Estado(ABC):
    @abstractmethod
    def entrar(self, dispensador): pass
    @abstractmethod
    def programar_dosis(self, dispensador, hora, medicamento): pass
    @abstractmethod
    def entregar_dosis(self, dispensador): pass
    @abstractmethod
    def omitir_dosis(self, dispensador): pass
    @abstractmethod
    def verificar_disponibilidad(self, dispensador): 
        return {"mensaje": "Disponibilidad verificada", "estado": dispensador.estado_actual}
    @abstractmethod
    def get_nombre(self): pass


# ════════════════════════════════════════════════════════════════════════════
#  CONCRETE STATES (ESTADOS CONCRETOS DEL PATRÓN)
# ════════════════════════════════════════════════════════════════════════════════
#  PATRÓN DE ESTADO: Las siguientes clases son implementaciones concretas del estado.
#    Cada una define cómo se comportan los métodos para un estado específico.

class EstadoEsperando(Estado):
    #  Estado 1: El dispensador está esperando que se programe una dosis.
    #    - programar_dosis() → Cambia a EstadoProgramado
    #    - entregar_dosis() → Error (no hay dosis programada)
    def entrar(self, dispensador):
        dispensador.estado_actual = self.get_nombre()
        return {"mensaje": "Sistema en modo espera", "estado": self.get_nombre()}

    def programar_dosis(self, dispensador, hora, medicamento):
        dispensador.dosis_programada = {"hora": hora, "medicamento": medicamento}
        return dispensador._cambiar_estado(EstadoProgramado())

    def entregar_dosis(self, dispensador):
        return {"error": "No hay dosis programadas para entregar", "estado": self.get_nombre()}

    def omitir_dosis(self, dispensador):
        return {"error": "No hay dosis programada que omitir", "estado": self.get_nombre()}

    def verificar_disponibilidad(self, dispensador):
        return {"mensaje": "Sistema en espera, verificando disponibilidad",
                "medicamento_disponible": dispensador.medicamento_disponible,
                "estado": self.get_nombre()}

    def get_nombre(self): return "Esperando"


class EstadoProgramado(Estado):
    # 📌 Estado 2: Ya hay una dosis programada, esperando la hora.
    #    - entregar_dosis() → Entrega la dosis y vuelve a Esperando
    #    - omitir_dosis() → Omite y vuelve a Esperando
    #    - programar_dosis() → Actualiza la dosis programada
    def entrar(self, dispensador):
        dispensador.estado_actual = self.get_nombre()
        return {"mensaje": "Dosis programada exitosamente", "estado": self.get_nombre()}

    def programar_dosis(self, dispensador, hora, medicamento):
        dispensador.dosis_programada = {"hora": hora, "medicamento": medicamento}
        return {"mensaje": "Dosis actualizada", "estado": self.get_nombre()}

    def entregar_dosis(self, dispensador):
        if dispensador.medicamento_disponible:
            med  = (dispensador.dosis_programada or {}).get("medicamento", "—")
            hora = (dispensador.dosis_programada or {}).get("hora", "—")
            registrar_toma(med, hora, "Entregado")
            dispensador.dosis_programada = None
            return dispensador._cambiar_estado(EstadoEsperando())
        return dispensador._cambiar_estado(EstadoAlertaFaltaDosis())

    def omitir_dosis(self, dispensador):
        med  = (dispensador.dosis_programada or {}).get("medicamento", "—")
        hora = (dispensador.dosis_programada or {}).get("hora", "—")
        registrar_toma(med, hora, "Omitido")
        dispensador.dosis_programada = None
        resultado = dispensador._cambiar_estado(EstadoEsperando())
        resultado["mensaje"] = "Dosis omitida y registrada"
        return resultado

    def verificar_disponibilidad(self, dispensador):
        return {"mensaje": "Verificando disponibilidad para dosis programada",
                "medicamento_disponible": dispensador.medicamento_disponible,
                "estado": self.get_nombre()}

    def get_nombre(self): return "Programado"


class EstadoAlerta(Estado):
    # 📌 Estado 3: La hora programada llegó, se activa una alerta.
    #    - Se activa automáticamente cuando la hora actual = hora programada (via tick())
    #    - entregar_dosis() → Entrega la dosis
    #    - omitir_dosis() → Omite la dosis
    #    - programar_dosis() → Error (debe confirmar o descartar primero)
    """Auto-triggered when scheduled time is reached."""
    def entrar(self, dispensador):
        dispensador.estado_actual = self.get_nombre()
        return {"mensaje": "¡Es hora de tu dosis!", "estado": self.get_nombre()}

    def programar_dosis(self, dispensador, hora, medicamento):
        return {"error": "Confirma o descarta la dosis actual primero", "estado": self.get_nombre()}

    def entregar_dosis(self, dispensador):
        if dispensador.medicamento_disponible:
            med  = (dispensador.dosis_programada or {}).get("medicamento", "—")
            hora = (dispensador.dosis_programada or {}).get("hora", "—")
            registrar_toma(med, hora, "Entregado")
            dispensador.dosis_programada = None
            return dispensador._cambiar_estado(EstadoEsperando())
        return dispensador._cambiar_estado(EstadoAlertaFaltaDosis())

    def omitir_dosis(self, dispensador):
        med  = (dispensador.dosis_programada or {}).get("medicamento", "—")
        hora = (dispensador.dosis_programada or {}).get("hora", "—")
        registrar_toma(med, hora, "Omitido")
        dispensador.dosis_programada = None
        resultado = dispensador._cambiar_estado(EstadoEsperando())
        resultado["mensaje"] = "Dosis omitida y registrada"
        return resultado

    def verificar_disponibilidad(self, dispensador):
        return {"mensaje": "ALERTA: Es hora de la dosis", "estado": self.get_nombre()}

    def get_nombre(self): return "Alerta"


class EstadoAlertaFaltaDosis(Estado):
    # 📌 Estado 4: El medicamento no está disponible.
    #    - Se activa cuando se intenta entregar pero medicamento_disponible = False
    #    - reabastecer() → Recarga el medicamento y vuelve a Esperando
    #    - programar_dosis() → Error (debe reabastecer primero)
    def entrar(self, dispensador):
        dispensador.estado_actual = self.get_nombre()
        return {"mensaje": "¡ALERTA! No hay medicamento disponible", "estado": self.get_nombre()}

    def programar_dosis(self, dispensador, hora, medicamento):
        return {"error": "Reabastezca el medicamento antes de programar", "estado": self.get_nombre()}

    def entregar_dosis(self, dispensador):
        return {"error": "Sin medicamento disponible", "estado": self.get_nombre()}

    def omitir_dosis(self, dispensador):
        return {"error": "No hay dosis activa que omitir", "estado": self.get_nombre()}

    def verificar_disponibilidad(self, dispensador):
        return {"mensaje": "ALERTA: Medicamento no disponible", "estado": self.get_nombre()}

    def get_nombre(self): return "Alerta_Falta_Dosis"


# ==============================================================================
#  DISPENSADOR (CONTEXTO DEL PATRÓN DE ESTADO)
# ==============================================================================
# PATRÓN DE ESTADO: Esta es la clase CONTEXTO que mantiene el estado actual
#    y delega las operaciones al objeto Estado correspondiente.
#    No importa qué estado tenga, siempre usa los mismos métodos públicos.
class DispensadorMedicamento:
    MEDICAMENTOS = {
        "Paracetamol":   {"dosis_mg": 500,  "intervalo_h": 6},
        "Ibuprofeno":    {"dosis_mg": 400,  "intervalo_h": 8},
        "Amoxicilina":   {"dosis_mg": 875,  "intervalo_h": 12},
        "Omeprazol":     {"dosis_mg": 20,   "intervalo_h": 24},
        "Metformina":    {"dosis_mg": 850,  "intervalo_h": 8},
        "Losartan":      {"dosis_mg": 50,   "intervalo_h": 24},
        "Atorvastatina": {"dosis_mg": 20,   "intervalo_h": 24},
    }

    def __init__(self):
        # 🔑 PATRÓN DE ESTADO: self._state almacena el objeto de estado actual
        #    Comienza en EstadoEsperando()
        self._state               = EstadoEsperando()
        self.estado_actual        = "Esperando"
        self.dosis_programada     = None
        self.medicamento_disponible = True
        self.historial_sesion     = []   # in-memory session log (last 200)

    def _cambiar_estado(self, nuevo_estado):
        # 🔄 PATRÓN DE ESTADO: Cambia de estado ejecutando:
        #    1. Guarda el estado anterior
        #    2. Llama a nuevo_estado.entrar(self) para ejecutar la lógica del nuevo estado
        #    3. Actualiza self._state al nuevo estado
        prev     = self.estado_actual
        resultado = nuevo_estado.entrar(self)
        self._state = nuevo_estado
        self._log({
            "timestamp":       datetime.now().isoformat(),
            "estado_anterior": prev,
            "estado_nuevo":    resultado.get("estado", self.estado_actual),
            "mensaje":         resultado.get("mensaje", ""),
        })
        return resultado

    def _log(self, entry):
        self.historial_sesion.append(entry)
        if len(self.historial_sesion) > 200:
            self.historial_sesion = self.historial_sesion[-200:]

    # Auto-trigger: called by the scheduler every minute
    def tick(self):
        """Check if current time matches scheduled dose time."""
        with _lock:
            if self.estado_actual != "Programado" or not self.dosis_programada:
                return
            hora_prog = self.dosis_programada.get("hora", "")
            if not hora_prog:
                return
            now_hhmm = datetime.now().strftime("%H:%M")
            if now_hhmm == hora_prog:
                self._cambiar_estado(EstadoAlerta())

    # Public API
    # PATRÓN DE ESTADO: DELEGACIÓN
    #    Los siguientes métodos públicos NO deciden el comportamiento directamente.
    #    En cambio, DELEGAN la operación al objeto de estado actual (self._state).
    #    El resultado dependerá completamente de cuál sea el estado actual.
    
    def programar_dosis(self, hora, medicamento):
        # Delega a: self._state.programar_dosis(self, hora, medicamento)
        # Comportamiento diferente según el estado:
        #   - EstadoEsperando: Permite programar → Cambia a EstadoProgramado
        #   - EstadoProgramado: Permite actualizar
        #   - EstadoAlerta: Rechaza (error)
        #   - EstadoAlertaFaltaDosis: Rechaza (error)
        with _lock:
            resultado = self._state.programar_dosis(self, hora, medicamento)
            self._log({"timestamp": datetime.now().isoformat(),
                       "accion": "programar_dosis", "resultado": resultado})
            return resultado

    def entregar_dosis(self):
        # Delega a: self._state.entregar_dosis(self)
        # Comportamiento diferente según el estado:
        #   - EstadoEsperando: Error (no hay dosis programada)
        #   - EstadoProgramado: Entrega la dosis → Cambia a Esperando
        #   - EstadoAlerta: Entrega la dosis → Cambia a Esperando
        #   - EstadoAlertaFaltaDosis: Error (sin medicamento)
        with _lock:
            resultado = self._state.entregar_dosis(self)
            self._log({"timestamp": datetime.now().isoformat(),
                       "accion": "entregar_dosis", "resultado": resultado})
            return resultado

    def omitir_dosis(self):
        # Delega a: self._state.omitir_dosis(self)
        # Comportamiento diferente según el estado:
        #   - EstadoEsperando: Error (no hay dosis)
        #   - EstadoProgramado: Omite y vuelve a Esperando
        #   - EstadoAlerta: Omite y vuelve a Esperando
        #   - EstadoAlertaFaltaDosis: Error
        with _lock:
            resultado = self._state.omitir_dosis(self)
            self._log({"timestamp": datetime.now().isoformat(),
                       "accion": "omitir_dosis", "resultado": resultado})
            return resultado

    def verificar_disponibilidad(self):
        # Delega a: self._state.verificar_disponibilidad(self)
        # El mensaje devuelto depende del estado actual
        with _lock:
            return self._state.verificar_disponibilidad(self)

    def reabastecer(self):
        with _lock:
            self.medicamento_disponible = True
            if self.estado_actual == "Alerta_Falta_Dosis":
                resultado = self._cambiar_estado(EstadoEsperando())
            else:
                resultado = {"mensaje": "Medicamento reabastecido", "estado": self.estado_actual}
            self._log({"timestamp": datetime.now().isoformat(),
                       "accion": "reabastecer", "resultado": resultado})
            return resultado

    def get_estado_actual(self):
        with _lock:
            return {
                "estado":                  self.estado_actual,
                "dosis_programada":        self.dosis_programada,
                "medicamento_disponible":  self.medicamento_disponible,
                "historial":               self.historial_sesion[-50:],
                "medicamentos_disponibles": list(self.MEDICAMENTOS.keys()),
                "server_time":             datetime.now().strftime("%H:%M:%S"),
            }


# ==============================================================================
#  SINGLETON + BACKGROUND SCHEDULER
# ==============================================================================
dispensador = DispensadorMedicamento()

def _scheduler():
    """Runs every 30 seconds, triggers auto-alert when time matches."""
    import time
    while True:
        time.sleep(30)
        try:
            dispensador.tick()
        except Exception:
            pass

_t = threading.Thread(target=_scheduler, daemon=True)
_t.start()


# ==============================================================================
#  ROUTES
# ==============================================================================
@app.route('/api/estado', methods=['GET'])
def obtener_estado():
    try:
        return jsonify(dispensador.get_estado_actual())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/programar', methods=['POST'])
def programar_dosis():
    try:
        data = request.get_json(force=True, silent=True) or {}
        hora        = data.get('hora', '').strip()
        medicamento = data.get('medicamento', '').strip()
        if not hora or not medicamento:
            return jsonify({"error": "Se requieren hora y medicamento"}), 400
        resultado = dispensador.programar_dosis(hora, medicamento)
        return jsonify(resultado), (400 if 'error' in resultado else 200)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/entregar', methods=['POST'])
def entregar_dosis():
    try:
        resultado = dispensador.entregar_dosis()
        return jsonify(resultado), (400 if 'error' in resultado else 200)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/omitir', methods=['POST'])
def omitir_dosis():
    try:
        resultado = dispensador.omitir_dosis()
        return jsonify(resultado), (400 if 'error' in resultado else 200)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/verificar', methods=['GET'])
def verificar():
    try:
        return jsonify(dispensador.verificar_disponibilidad())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/reabastecer', methods=['POST'])
def reabastecer():
    try:
        return jsonify(dispensador.reabastecer())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/historial', methods=['GET'])
def historial():
    try:
        limit = int(request.args.get('limit', 50))
        return jsonify({"historial": obtener_historial_db(limit)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


# ==============================================================================
if __name__ == '__main__':
    init_db()
    print("MedDispenser — http://localhost:5000")
    app.run(debug=True, port=5000, threaded=True, use_reloader=False)