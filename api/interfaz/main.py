import json
import os
import urllib.error
import urllib.request
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

#127.0.0.1:8000, en vez de utilizar el puerto, uso el nombre del contenedor, para no tener la interfaz y la api en el mismo puerto
#Busca en las variables de entorno (venv, o en las que pasemos a través de Dockerfile/compose)
API_URL = os.environ.get("API_URL", "http://api:8000")  # api es el nombre del contenedor de mi backend
app = FastAPI(title="Interfaz de consultas")

PAGINA = """
<!DOCTYPE html>
<meta charset="UTF-8">
<title>Asistente de soporte</title>
<h1>Asistente de soporte</h1>
<input id="q" size="40" placeholder="Escribe tu pregunta aquí (ej: Devolucion?)">
<button onclick="preguntar()">Preguntar</button>
<pre id="r"></pre>
<script>
async function preguntar() {
    const q = encodeURIComponent(document.getElementById("q").value);
    const r = await fetch("/preguntar?texto=" + q);
    document.getElementById("r").textContent = JSON.stringify(await r.json(), null, 2);
}
</script>
"""

@app.get("/", response_class=HTMLResponse)
def inicio():
    return PAGINA

@app.get("/salud")
def salud():
    return {"status": "ok", "api": API_URL}

@app.get("/preguntar")
def preguntar(texto: str): #textop del input
    datos = json.dumps({"pregunta": texto}).encode()
    peticion = urllib.request.Request(
        API_URL + "/consultas_v2",
        data=datos,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(peticion, timeout=5) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return JSONResponse(json.loads(e.read()), status_code=e.code)
    except OSError:
        return JSONResponse(
            {"codigo": "api_no_disponible", "mensaje": "No se pudo conectar con la API"}, status_code=502,
        )