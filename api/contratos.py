from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

#Es una Excepción que quiero que se levante cuando algo de mis contratos no se cumpla
class ContratoIncumplido(Exception):
    pass 

##Versión RELOADED de Fragmento
#Document - RAG
#page_content, metadata
class Document(BaseModel):
    model_config = ConfigDict(extra="forbid") #extra="forbid" rechaza el dato AL INSTANTE y avisa qué campo sobra y falta
    page_content: str
    metadata: dict[str, str]

#AIMessage - Langchain
#content
class AIMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str

#Función "guardia". Encargada de validar cualquier dato vs el molde esperado
def exigir(tipo, valor, componente: str):
    try:
        TypeAdapter(tipo).validate_python(valor) #valido el valor vs el tipo
    except ValidationError as error:
        problemas = "; ".join(
            f"{'.'.join(str(p) for p in e ['loc']) or 'valor'}: {e['msg']}"
            for e in error.errors()
        )
        mensaje = f"{componente} no cumple con el contrato: {problemas}"
        raise ContratoIncumplido(mensaje) from None

    

