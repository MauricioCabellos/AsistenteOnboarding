import time #latencia
import json #registrar en un jsonl la info
from contextlib import contextmanager #administrador de contexto
from datetime import datetime, timezone
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

from rag_indexer import cargar_vectorstore, formatear_contexto

load_dotenv()
modelo = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")

#Plantilla que me obligue a usar solo el contexto recuperado y a citar [1], [2]
PROMPT_TEMPLATE = """Responde la pregunta usando SOLO el contexto de abajo. Cita la fuente de cada afirmación con su número entre corchetes, como [1]. Si el contexto no alcanza para responder, dilo explícitamente en vez de inventar

Contexto:
{contexto}

Pregunta:
{pregunta}

Respuesta

"""

def aprox_tokens(texto: str) ->int:
    return len(texto) // 4

#Latencia
@contextmanager
def medir(tiempos: dict, etapa: str):
    """
    Cronometrar bloques de código (sin "ensuciar" la lógica)
    Uso:
        with medir(tiempos, "nombre_etapa"): #ej: "embedding_y_consulta"
        #Código que quier medir
        retriever = vs.as_retriever....
        chunks = ....
    """

    #1 Antes del bloque with
    inicio = time.perf_counter() #empiezo a contar el tiempo

    #2 Pausa (yield): le cede el control al código que puse en el bloque de código dentro del with
    yield

    #3 Despues del bloqueo with: cuando el código termina, vuelvo aquí y detengo el tiempo
    tiempos[etapa] = time.perf_counter() - inicio #Tiempo total en el que se ejecutó esa etapa/tarea


#Calculo de costos (tokens_entrada, tokens_salida, tarifa_entrada, tarifa_salida)
def calcular_costo(tokens_entrada: int, tokens_salida: int, tarifa_entrda_x1M: float = .3, tarifa_salida_x1M: float= 2.5) -> float:
    """
    Calcula el costo monetario real de la consulta con contexto de mi RAG
    """
    costo_entrada = (tokens_entrada / 1000000) * tarifa_entrda_x1M
    costo_salida = (tokens_salida / 1000000) * tarifa_salida_x1M

    return round(costo_entrada + costo_salida, 6)


#Registrar consulta
def registrar_consulta(vectorstore, pregunta: str, k: int = 3) -> dict:
    """
    Ejecutar de punta a punta el proceso completo con RAG. (Recuperación + Prompt con contexto + Generación con Gemini).
    Medir la latencia de cada etapa y extraer los tokens consumidos (reales) y el costo de éstos
    """
    tiempos = {} #Aquí almaceno la latencia de cada etapa

    #chat_model = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
    
    #Etapa 1: Embed y la búsqueda vectorial (consulta a mi vs)
    with medir(tiempos, "embed_y_busqueda"):
        retriever = vectorstore.as_retriever(search_kwargs={"k": k})
        chunks = retriever.invoke(pregunta)

    #Etapa 2: Armado del prompt (agregand el contexto/chunks formateados)
    with medir(tiempos, "armado_prompt"):
        contexto, citas = formatear_contexto(chunks)
        prompt = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta)

    #Etapa 3: Generación de la respuesta con Gemini
    with medir(tiempos, "generacion"):
        respuesta = modelo.invoke(prompt)

    #Respuesta tiene usage_metadata -> tokens se gastaron. respuesta["usage_metadata"]["input_tokens"], respuesta["usage_metadata"]["output_tokens"]
    tokens_reales = dict(respuesta.usage_metadata) if respuesta.usage_metadata else None

    costo_usd = None

    if tokens_reales:
        costo_usd = calcular_costo(
            tokens_entrada = tokens_reales.get("input_tokens", 0),
            tokens_salida = tokens_reales.get("output_tokens", 0) #mis output tokens ya incluye los tokens de razonamiento
        )

    #Factor crecimiento: comparación de cuánto creció el texto de entrada vs la pregunta original
    factor_crecimiento = round(len(prompt) / len(pregunta), 1)

    #Construir el diccionario con toda la info que obtuvimos
    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pregunta": pregunta,
        "k": k,
        "respuesta_generda": respuesta.content,
        "citas_disponibles": citas,
        "tiempo_ms": {etapa: round(seg * 1000, 2) for etapa, seg in tiempos.items()},
        "tiempo_total_ms": round(sum(tiempos.values()) * 1000, 2),
        "factor_crecimiento": f"{factor_crecimiento}x",
        "tokens": tokens_reales,
        "costo_estimado_usd": f"{costo_usd:.6f}"
    }

    return registro

def guardar_registro_jsonl(regristo: dict, ruta_archivo: str = "registro_latencia_costo_rag.jsonl"):
    """
    Guarda cada corrida/registro generado y lo agrega a un json
    """
    with open(ruta_archivo, "a", encoding="utf-8") as f: #la "a" agrega al final del archivo
        f.write(json.dumps(registro, ensure_ascii=False)+"\n")

    print("Registro guardado en {ruta_archivo}")




if __name__ == "__main__":
    CARPETA_DB = "vectorstore_ejemplo"
    K = 6
    vs = cargar_vectorstore(CARPETA_DB)

    pregunta = "Cuántos intentos hace el cliente ante un TimeoutError y cuánto espera entre cada uno?"

    # tiempos = {}
    # with medir(tiempos, "embed_y_busqueda"):
    #     retriever = vs.as_retriever(search_kwargs={"k": K})
    #     chunks = retriever.invoke(pregunta)

    # contexto, citas = formatear_contexto(chunks)
    # prompt_con_rag = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta)

    # print(f"Pregunta sola. Caracteres: {len(pregunta)}, Tokens Aprox: {aprox_tokens(pregunta)}")
    # print(f"Prompt con RAG. Caracteres: {len(prompt_con_rag)}, Tokens Aprox: {aprox_tokens(prompt_con_rag)}")
    # print("Factore de crecimiento:", round(len(prompt_con_rag) / len(pregunta), 1), "x")      

    # print("Tiempos:", tiempos)

    registro = registrar_consulta(vs, pregunta, K)
    print(registro)

    guardar_registro_jsonl(registro)

    """
    FLUJO NORMAL

    #Etapa 1: Embed y la búsqueda vectorial (consulta a mi vs)
    retriever = vectorstore.as_retriever(search_kwargs={"k": k})
    chunks = retriever.invoke(pregunta)
    
    #Etapa 2: Armado del prompt (agregand el contexto/chunks formateados) 
    contexto, citas = formatear_contexto(chunks)
    prompt = PROMPT_TEMPLATE.format(contexto=contexto, pregunta=pregunta)
    
    #Etapa 3: Generación de la respuesta con Gemini
    respuesta = modelo.invoke(prompt)
    """