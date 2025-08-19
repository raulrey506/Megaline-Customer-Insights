# Megaline-Insights-Voila

Proyecto de análisis de datos de clientes de Megaline desplegado en Render con Voilà.  
Permite a reclutadores visualizar un Jupyter Notebook interactivo en la web, mostrando patrones de consumo y uso de planes sin necesidad de instalar software.

## Cómo usar este proyecto

1. Sube estos archivos a un repositorio en GitHub.
2. En Render, crea un **Web Service** conectado a tu repo.
3. Configura:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `voila notebook.ipynb --port=$PORT --no-browser --strip_sources=False`
4. Render generará una URL pública para tu notebook.

---
Creado para mostrar habilidades de análisis de datos de manera práctica y profesional.
