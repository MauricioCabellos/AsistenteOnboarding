#Herramientas Personalizadas
#Intro a Memoria

from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_core.prompts import(ChatPromptTemplate, MessagesPlaceholder)
from langchain_core.runnables import RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_classic.agents import(AgentExecutor, create_tool_calling_agent)
from pydantic import BaseModel, Field, ValidationError
from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.runnables.history import RunnableWithMessageHistory

import queue
import threading
import sys
import json
from datetime import datetime, timezone

#Configuraciones e Inicializaciones
load_dotenv()
modelo = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")

#Persistencia y Análisis de Trazabilidad
def registrar_traza(session_id: str, entrada: str, resultado: dict) -> None:
    #Resultado va a ser un diccionario con entrada, chat history, intermediate steps {action {tool, tool input}, observation}
    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "entrada": entrada,
        "acciones": [
            {
                "herramienta": accion.tool,
                "argumentos": accion.tool_input,
                "salida": observacion
            }
            for accion, observacion in resultado.get("intermediate_steps", [])
        ],
        "respuesta_final": resultado["output"]
    }

    with open("trazas_agente.jsonl", "a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")


#Auditoría/Human in the loop
registro_aprobaciones = []

def esperar_aprobacion(mensaje: str, tiempo_limite_segundos: int = 30) -> bool:
    cola_respuesta = queue.Queue()

    def pedir_entrada():
        try:
            texto = input(mensaje)
            cola_respuesta.put(texto.strip().lower())
        except(EOFError, KeyboardInterrupt):
            cola_respuesta.put("")

    hilo = threading.Thread(target=pedir_entrada, daemon=True)
    hilo.start()

    try:
        respuesta = cola_respuesta.get(timeout=tiempo_limite_segundos)
        return respuesta == "s"
    except queue.Empty:
        print("Tiempo de espera agotado. Solicitud denegada por timeout.")
        return False

def registrar_aprobacion(herramienta: str, argumentos: dict, aprobado: bool) ->None:
    registro_aprobaciones.append({
        "herramienta": herramienta,
        "argumentos": argumentos,
        "aprobado": aprobado,
        "fecha_hora": datetime.now().isoformat()
    })

#Esquemas de validación
class ArgumentosConsultaEnvio(BaseModel):
    """
    Esquema para documentar y validar argumentos campo por campo ante el LLM.
    """
    numero_seguimiento: str = Field(
        description="Número de seguimiento del envío, por ejemplo 'AR129012'."
    )
    incluir_historial: bool = Field(
        default=False,
        description="Si es True, incluye el historial completo de los estados, no solo el actual."
    )

#Base de datos
ESTADOS = {
    "AR12345": {
        "actual": "En tránsito. Entrega estimada de 2 días.",
        "historial":[
            "Recibido en depósito",
            "En tránsito"
        ]
    },
    "AR67890": {
            "actual": "Entregado.",
            "historial":[
                "Recibido en depósito",
                "En tránsito"
            ]
        }
}

#Herramientas
#@tool("nuevo_nombre_del_tool")
@tool(args_schema=ArgumentosConsultaEnvio) #LangChain transforma esta clase en un esquema JSON que se envía al LLM. Por lo tanto el modelo lo lee textualmente
def consultar_estado_envio_detallado(numero_seguimiento: str, incluir_historial: bool = False):
    """
    Consulta el estado de un envío con la opción de incluir el historial completo.
    """
    envio = ESTADOS.get(numero_seguimiento)
    if envio is None:
        return f"No se encontró un envío con el número {numero_seguimiento}."

    if not incluir_historial:
        return envio["actual"]

    historial = ", ".join(envio["historial"])
    return f"{envio['actual']}. (Historial: {historial})"

@tool
def calcular_costo_envio(peso_kg: float, distancia_km: float) -> str:
    """
    Calcula el costo estimado de un venío según su peso y la distancia a recorrer. Usa cuando el usuario pregunta cuánto va a costar enviar un producto
    """
    costo = 500 + (peso_kg * 120) + (distancia_km * 3)
    return f"El costo estimado es de ${costo:.2f}"

@tool
def generar_reembolso(numero_pedido: str, monto: float) -> str:
    """
    Genera un reembolso económico para un pedido. Acción irreversible: requiere aprobación humana antes de ejecutarse.
    """
    mensaje = f"[SUPERVISIÓN HUMANA REQUERIDA] El usuario solicita reembolsar ${monto} para el pedido {numero_pedido}. ¿Desea aprobar esta acción? (s/n)"
    
    #Congela el proceso hasta que el humano de el visto bueno
    aprobado = esperar_aprobacion(mensaje, tiempo_limite_segundos=30)

    #Registrar en la lista si se aprobó o rechazó el reembolso
    registrar_aprobacion(
        herramienta="generar_reembolso",
        argumentos={"numero_pedido": numero_pedido, "monto": monto},
        aprobado=aprobado
    )

    if not aprobado:
        return "Reembolso no aprobado por el supervisor o cancelado por TimeOut"

    #Acciones para regresar el dinero (ej llamada a pasarela de pagos)
    return f"El reembolso de ${monto} para el pedido {numero_pedido} ha sido procesado exitosamente."

#Siguiente Tool

#Listado de herramientas
herramientas = [consultar_estado_envio_detallado, calcular_costo_envio, generar_reembolso]

#Gestión de Historial de Memoria
historiales = {}

def obtener_historial(session_id: str):
    if session_id not in historiales:
        historiales[session_id] = InMemoryChatMessageHistory()
    return historiales[session_id]

#Construcción del agente, plantilla y ejecutor
prompt_agente = ChatPromptTemplate.from_messages([
    ("system", "Eres un asistente de logistica que responde preguntas usando las herramientas disponibles."),
    MessagesPlaceholder("chat_history"),
    ("human", "{entrada}"),
    MessagesPlaceholder("agent_scratchpad")
])

agente = create_tool_calling_agent(modelo, herramientas, prompt_agente)

ejecutor_agente = AgentExecutor(
    agent=agente,
    tools=herramientas,
    verbose=True, #Imprime los pasos que va siguiendo
    return_intermediate_steps=True
)

#kwarks
limpiar_salida = RunnableLambda(
    lambda d: {**d, "output": d["output"][0]["text"] if isinstance(d.get("output"), list) else d.get("output")}
)

cadena_agente = ejecutor_agente | limpiar_salida

#Agente con memoria - obtener_historial

agente_con_memoria = RunnableWithMessageHistory(
    cadena_agente,
    obtener_historial,
    input_messages_key="entrada",
    history_messages_key="chat_history",
    output_messages_key="output"
)

#Ejecución
if __name__ == "__main__":
    # resultado = ejecutor_agente.invoke(
    #     {"entrada": "Cuál es el estado del envío AR12345 incluyendo el historial?"}
    # )
    # print("Respuesta: ", resultado["output"][0]["text"])
    
    # config1 = {"configurable": {"session_id": "cliente_456"}}
    # resultado1 = agente_con_memoria.invoke(
    #     {"entrada": "Cuál es el estado del envío AR12345 incluyendo el historial?"},
    #     config1
    # )

    # print("Turno 1: ", resultado1["output"])

    # resultado2 = agente_con_memoria.invoke(
    #     {"entrada": "y ese mismo envío ya fue entregado?"},
    #     config1
    # )

    # print("Turno 2: ", resultado2["output"])

    # config2 = {"configurable": {"session_id": "cliente_789"}}
    # resultado3 = agente_con_memoria.invoke(
    #     {"entrada": "Cuánto cuesta enviar un paquete de 3kg a 300km?"},
    #     config2
    # )

    # print("Turno 3: ", resultado3["output"])

    # resultado4 = agente_con_memoria.invoke(
    #     {"entrada": "y cuánto costaría con el doble de peso?"},
    #     config2
    # )

    # print("Turno 4: ", resultado4["output"])

    # config_reembolso = {"configurable": {"session_id": "cliente_123"}}

    # resultado_reembolso = agente_con_memoria.invoke(
    #     {"entrada": "Mi pedido P12345 llegó en mal estado, exijo un reembolso de mis 25000 pesos "},
    #     config_reembolso
    # )
    # print("Resultado: ", resultado_reembolso["output"])
    
    # print("Registro de reembolsos: ", registro_aprobaciones)
    # for registro in registro_aprobaciones:
    #     print(registro)

    config_costo = {"configurable": {"session_id": "cliente 123"}}
    entrada = "Cuánto me cuesta enviar un paquere de 2.5kg a 50km?"
    resultado_costo = agente_con_memoria.invoke(
        {"entrada": entrada},
        config_costo
    )

    print(resultado_costo["output"])

    registrar_traza(session_id=config_costo["configurable"]["session_id"], entrada=entrada, resultado=resultado_costo)