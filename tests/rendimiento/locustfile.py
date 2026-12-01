"""
Prueba de carga con Locust (RNF 3 y 6): usuarios simultáneos usando la API.

Con el backend encendido (uvicorn login:app --app-dir backend --port 8000) y los usuarios de prueba creados
(python scripts/crear_usuarios_demo.py):

    locust -f tests/rendimiento/locustfile.py --host http://localhost:8000 --headless -u 20 -r 5 -t 60s
"""
import random

from locust import HttpUser, between, task


class Analista(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self):
        r = self.client.post("/auth/login", json={"email": "analista@prueba.com", "password": "Clave12345"})
        self.cabecera = {"Authorization": f"Bearer {r.json()['access_token']}"}

    @task(4)
    def indicadores(self):
        self.client.get("/indicadores", headers=self.cabecera, name="/indicadores")

    @task(3)
    def detalle_paginado(self):
        pagina = random.randint(1, 20)
        self.client.get(f"/incidentes?pagina={pagina}&tamanio=50", headers=self.cabecera, name="/incidentes")

    @task(2)
    def filtro_dane(self):
        self.client.get("/incidentes?codigo_dane=05&tamanio=50", headers=self.cabecera, name="/incidentes?dane")

    @task(1)
    def comparacion(self):
        self.client.get("/comparacion?departamento_a=ANTIOQUIA&departamento_b=VALLE DEL CAUCA",
                        headers=self.cabecera, name="/comparacion")
