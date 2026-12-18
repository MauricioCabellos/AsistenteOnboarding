from pydantic import BaseModel, Field, ConfigDict

class Consulta(BaseModel):
    #pregunta: str
    model_config = ConfigDict(str_strip_whitespace=True)
    
    pregunta: str = Field(
        description="Pregunta del usuario, en lenguaje natural",
        examples=["¿Cuál es el plazo para devolucion?"],
        #VALIDACIONES
        min_length=3, #mínimo de caracteres que debe tener la pregunta
        max_length=500 #máximo de caracteres que debe tener la pregunta
        #Permite ahorrar costos al llamar LLM o RAG

    )
    
    """
    edad: int = Field(
        ge=18, #Greather than, mayor que 18, ge Greater or equal
        lt=65, #Less than, menor que 65, le Less or equal
        multiple_of=5, #Valores que sean múltiplos de 5
    )

    rut: str = Field(
        pattern= 'Expresión regular para validar el rut chileno',
        )
    """

class Respuesta(BaseModel):
    respuesta: str
    fuentes: list[str]

class EstadoEnvio(BaseModel):
    pedido_id: str
    estado: str