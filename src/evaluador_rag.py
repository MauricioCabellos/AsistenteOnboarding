from rag_indexer import cargar_vectorstore
from datetime import date

def precision_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) -> float:
    """
    ids_recuperados los que me trajo el retriever
    De los 'k' chunks que me trajo el retriever, qué fracción realmente sirve?
    Devuelve 0.0 si el retriever no devolvió ningún id
    """
    if not ids_recuperados:
        return 0.0

    #Recorro uno por uno cada ID que devolvió el retriever, si existe en ids_relevantes lo agrego a la lista de acertados

    acertados = [i for i in ids_recuperados if i in ids_relevantes]

    return len(acertados) / len(ids_recuperados)

def recall_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) ->float | None:
    """
    De todos los chunks relevantes que existen en mi corpus, qué fracción logré rescatar?
    Devuelve None si la pregunta no tiene respuesta en el corpus (ids_relevantes es vacío)
    """
    if not ids_relevantes:
        return None

    acertados = [i for i in ids_recuperados if i in ids_relevantes]
    return len(acertados) / len(ids_relevantes)

def f1_score(precision: float, recall: float | None) -> float:
    """
    Media armónica entre precision y exhaustividad: equilibrio entre ambos para comparar configutaciones distintas de k o chunk_size.
    """
    if recall is None or (precision + recall) == 0:
        return 0.0

    return 2 * precision * recall / (precision + recall)

def evaluar_recuperacion(retriever, casos: list[dict], k: int = 3):
    """
    Correr cada caso del conjunto de evaluaciones contra el retreaver real de Chroma y va a calculr precision, recall y F1
    """
    resultados =[]

    for caso in casos:
        #1 Consultamos al retriever cuáles son los chunks que me regresa la invocación. (si gasta tokens)
        chunks = retriever.invoke(caso["pregunta"])

        #2 Extraer los IDs
        ids_recuperados = [c.id for c in chunks]

        #3 Calculamos las métricas
        p = precision_at_k(ids_recuperados, caso["ids_relevantes"])
        r = recall_at_k(ids_recuperados, caso["ids_relevantes"])
        f1 = f1_score(p, r)

        #4 Agregar esas métricas a los resultados
        resultados.append({
            "pregunta": caso["pregunta"],
            "ids_recuperados": ids_recuperados,
            "precision": p,
            "recall": r,
            "f1": f1
        })

        return resultados

def guardar_reporte(ruta_archivo: str, resultados: list[dict], k: int, chunk_size: int = 200, chunk_overlap: int = 30):
    """Guarda el registro en un .txt para compararlo cuando cambies k o chunk_size."""
    with open(ruta_archivo, "w", encoding="utf-8") as archivo:
        archivo.write(f"Fecha: {date.today()}\n")
        archivo.write(f"Configuracion: k={k}, chunk_size={chunk_size}, chunk_overlap={chunk_overlap}\n\n")

        for r in resultados:
            recall_txt = "n/a" if r["recall"] is None else f"{r['recall']:.2f}"
            archivo.write(f"P={r['precision']:.2f} | R={recall_txt} | F1={r['f1']:.2f} | {r['pregunta']}\n")
    print(f"\nReporte guardado en '{ruta_archivo}'")




if __name__ == "__main__":
    CARPETA_DB = "vectorstore_ejemplo"
    K = 2
    vs = cargar_vectorstore(CARPETA_DB)

    pregunta = "Cuáles son los errores de credenciales inválidas?"
    ids_relevantes = {"9b3422cb-fc10-4c36-9fbb-3776ea741be9", "a8f03106-0baf-4b64-b067-2a61842d8872", "2e8f821b-2ee4-44b9-acf0-18f232e4d89a"}

    retriever = vs.as_retriever(search_kwargs={"k": K})
    chunks = retriever.invoke(pregunta) #Consulta
    print(chunks)
    ids_recuperados = [c.id for c in chunks]

    precision = precision_at_k(ids_recuperados, ids_relevantes)
    print("Precision: ", precision)

    exhaustividad = recall_at_k(ids_recuperados, ids_relevantes)
    print("Exhaustivdad: ", exhaustividad)

    """
    Precisión: 
    Fórmula: Verdaderos Positivos / (Verdaderos Positivos + Falsos Positivos) 

    Exhaustividad (recall):
    Fórmula: Verdaderos Positivos / (Verdaderos Positivos + Falsos Negativos)
    """

    f1 = f1_score(precision, exhaustividad)
    print("F1 Score: ", f1)

    casos_evaluacion = [
        {"pregunta_1": "", "ids_relevantes": {"ids1", "ids2"}},
        {"pregunta_2": "", "ids_relevantes": {"ids1", "ids2"}},
        {"pregunta_3": "", "ids_relevantes": {"ids1", "ids2"}},
        {"pregunta_4": "", "ids_relevantes": {"ids1", "ids2"}}
    ]

    resultados = evaluar_recuperacion(retriever, casos_evaluacion, 3)
    print(resultados)

    guardar_reporte("resultados_evaluacion_rag.txt", resultados, 3)