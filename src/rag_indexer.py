from dotenv import load_dotenv #importa variables de entorno
from langchain_text_splitters import RecursiveCharacterTextSplitter #función para dividir (chunking)
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.documents import Document

load_dotenv()

#Auditar localmente que no haya chunks vacíos ni duplicados antes de gastar tokens en embeddings
def verificar_integridad(chunks, corpus_original):
    #Recorrer todos los chunks con sus respectivos índices y le quitamos espacios/saltos de línea
    #Guardo en la variable vacíos una lista de posiciones de cualquier fragmento que haya quedado en blanco
    vacios = [i for i, c in enumerate(chunks) if not c.page_content.strip()]

    #Extraigo el texto plano de cada objeto, lista
    textos = [c.page_content for c in chunks]

    #Set/conjunto, es una lista de valores únicos, sin elementos repetidos
    #Convierto la lista de textos en un set (para eliminar repetidos automáticamente) y si la longitud es distinta a la original, significa que tenemos chunks iguales
    hay_duplicados = len(textos) != len(set(textos))

    if vacios:
        raise ValueError(f"Se detectaron chunks vacíos en los índices: {vacios}")
    if hay_duplicados:
        print("Advertencia: Se detectaron chunks duplicados en el corpus.")

    #Sumar el total de caracteres de todos los chunks generados, versus el total de caracteres del corpus original
    total_chars_chunks = sum(len(c.page_content) for c in chunks)
    total_chars_corpus = sum(len(d) for d in corpus_original)

    #imprime el tamaño de los chunks y una comparación
    print(f"Integridad OK | Chunks: {len(chunks)} | Caracteres (corpus/chunks): {total_chars_corpus}/{total_chars_chunks}")

def indexar_corpus(corpus, persist_directory, chunk_size=200, chunk_overlap=30, es_documento=False):
    #dividir en fragmentos pequeños el corpus o texto
    splitter =RecursiveCharacterTextSplitter( #configuración para la división
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )
    #División, estoy convirtiéndolo en chunks
    if not es_documento:
        chunks = splitter.create_documents(corpus) #create_documents: me permite agregar metadatos
    else:
        chunks = splitter.split_documents(corpus)
    #ToDo: Crear ids y mandarlos

    #verificar_integridad(chunks, corpus)

    #Embedding
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")

    #si esta función recibe ids, actualiza los ids que ya existen y genera un nuevo chunk para los que no están
    #si no envío ids, se generan de manera automática 
    vector_store = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=persist_directory
    )

    return vector_store


def cargar_vectorstore(persist_directory):
    embeddings = GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")
    return Chroma(persist_directory=persist_directory, embedding_function=embeddings)


def eliminar_por_ids(vectorstore, ids_a_borrar):
    vectorstore.delete(ids=ids_a_borrar)

def agregar_documentos(vectorstore, nuevos_textos, prefijo_id, chunk_size=200, chunk_overlap=30):
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    nuevo_chunks = splitter.create_documents(nuevos_textos)

    #Crear los ids basado en la cantidad de chunks
    ids_nuevos = [f"{prefijo_id}_{i}" for i in range(len(nuevo_chunks))] 

    verificar_integridad(nuevo_chunks, nuevos_textos)

    try:
        vectorstore.add_documents(documents=nuevo_chunks, ids=ids_nuevos)
        print(f"Agregados {len(nuevo_chunks)} chunks con el prefijo {prefijo_id}")
    except Exception as error:
        print("Error al agregar nuevos documentos: ", error)

#Realiza la búsqueda semántica (por significado, no palabra exacta) y lo hace en el vectorstore
#Devuelve una lista con los resultados semejantes
def buscar_similares(vectorstore, pregunta, k=3):
    #el modelo LLM se encarga únicamente de hacer la traducción de la pregunta a vectores
    #Chroma se encarga de regresarme la lista con los chunks más precisos
    #Chroma mide la distancia Euclidiana (L2). Entre menor sea la distancia euclidiana (entre ambos puntos) más cercano es el significado
    
    resultados = vectorstore.similarity_search_with_score( 
        #similarity_search consume tokens en traducir la pregunta a vectores numéricos, como con los chunks
        #similarity_search_with_score entrega la distancia, el score se mide de 0 a 1
        query=pregunta,
        k=k #La cantidad de chunks que quiero que regrese
    )

    #Resultados va a tener page counter, con el contenido del chunk, y metadata, con el resultado de la fuente

    resultados_optimizados = []#para condicionar el score
    #Iterar para imprimir todos los resultados
    for i, (doc, score) in enumerate(resultados, start=1):
        print(f"[Resultado {i}] - Distancia (score): {score:.4f}")
        print(f"Contenido: {doc.page_content}")
        if score < .53: #con este if se puede limitar el score
            resultados_optimizados.append(resultados[i-1])
        if doc.metadata:
            print(f"Metadata: {doc.metadata}")

        return resultados

def formatear_contexto(chunks_recuperados):
    lineas = []
    citas = {}

    """
    chunks_recuperados = [

        {
            "page_content": "El usuario puede iniciar 3 veces sesión",
            "metadata": {
                "fuente": "manual_de_usuario.txt",
                "fecha": "2026-11-13"
            }
        },
        {},
        {}
    
    ]
    """

    for i, doc in enumerate(chunks_recuperados, start=1):
        #Si el chunk no se indexó con metadata["fuente"], devolverá "desconocida"
        fuente = doc.metadata.get("fuente", "desconocida") #"manual_de_usuario.txt"
        lineas.append(f"[{i}] {doc.page_content}") # [1] "El usuario puede iniciar 3 veces sesión"
        citas[i] = fuente #{1: "manual_de_usuario.txt"}

    contexto = "\n\n".join(lineas)
    return contexto, citas

    #podría limitar la distancia euclidiana a 0.55 por ejemplo para que si responda, y si está más lejos, que no la considere

def inspeccionar_chunks(vectorstore):
    datos = vectorstore.get() #recibo ids, documents y metadata 
    total = len(datos["ids"])
    print(f"-- INVENTARIO DE CHUNKS EN CHROMA (Total: {total}) --")

    for i, (chunk_id, texto, meta) in enumerate(zip(datos["ids"], datos["documents"], datos ["metadatas"]), start=1):
        print(f"[{i}] ID: {chunk_id}")
        print(f"Fuente/Meta: {meta}")
        resumen = texto.replace("\n", " ") [:100] #quita los saltos de línea y obten solo los primeros 100 caracteres
        print(f"Contenido: {resumen}...")



if __name__ == "__main__":
    CARPETA_DB = "vectorstore_ejemplo"

    # corpus = [
    #     "El cliente reintenta hasta 3 veces ante un TimeoutError, con espera creciente.",
    #     "El costo de cada llamado se calcula a partir de totalTokenCount.",
    #     "Las pruebas unitarias del cliente usan mocks y corren en menos de un segundo.",
    # ]

    # #indexar_corpus(corpus, CARPETA_DB) #Almacenar el texto  
    # #indexar_corpus(corpus="texto ejemplo", persist_directory="carpeta_vector", chunk_size=250, chunk_overlap=35)

    # vs = cargar_vectorstore(CARPETA_DB) #Carga la carpeta para poder consultarla o actualizarla más adelante
    # print("Chunks indexados: ", vs._collection.count()) #Imprime los Chunks Indexados

    # datos = vs.get()
    # print("IDs almacenados: ", datos["ids"])
    # print("Chunks almacenados: ", datos["documents"])

    # #eliminar_por_ids(vs, ['41fb3352-ac36-4c11-9416-1b3e14bec278'])  esta formula para eliminar chunks del vector store

    # nueva_politica = ["Los envíos nacionales tardan entre 3 y 5 días hábiles."]
    # #agregar_documentos(vs, nueva_política, "doc_nuevo", 150, 20)
    # agregar_documentos(
    #     vectorstore=vs,
    #     nuevos_textos=nueva_politica,
    #     prefijo_id="doc_nuevo",
    #     chunk_size=150,
    #     chunk_overlap=20
    # )

    # datos = vs.get()
    # print("IDs almacenados: ", datos["ids"])
    # print("Chunks almacenados: ", datos["documents"])

    vs = cargar_vectorstore(CARPETA_DB)
    # pregunta = "Qué hace el sistema cuando hay un fallo de red o tiempo de espera?"
    
    # chunks_recuperados = buscar_similares(vs, pregunta, k=2)

    # retriever = vs.as_retriever(search_kwargs={"k": 2})#Adapta lo que tenía en Chroma para poder utilizarlo en LangChain
    # #ventaja principal: puedo elegir si lo uso como Caneda o Agente | 
    # resultados = retriever.invoke("Cuánto tarda un envío en el mismo país?")
    # for r in resultados:
    #     print(r.page_content)

    #intalación adicional si queremos leer pdf, docs, etc.
    with open("manual_de_usuario.txt", "r", encoding="utf-8") as f:
        contenido = f.read()

    documentos = [Document(page_content=contenido, metadata={"fuente": "manual_de_usuario.txt", "fecha": "2026-11-13"})]

    #indexar_corpus(documentos, CARPETA_DB, es_documento=True) comentado para que no se vuelva a ingresar al manual de usuario
    
    datos = vs.get()
    print("IDs almacenados: ", datos["ids"])
    print("Chunks almacenados: ", datos["documents"])

    retriever = vs.as_retriever(search_kwargs={"k": 2})
    chunks_recuperados = retriever.invoke("Cuántos reintentos tengo ante un error?")

    contexto, citas = formatear_contexto(chunks_recuperados)

    print("--CONTEXTO FORMATEADO--")
    print(contexto)
    print("__DICCIONARIO DE CITAS--")
    print(citas)

    inspeccionar_chunks(vs)

    #ADVERTENCIA: CÓDIGO PARA BORRAR TODO EL VECTORE STOR
    #if os.path.exists(CARPETA_DB):
    #    shutil.rmtree(CARPETA_DB)