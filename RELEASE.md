# Modelos de mercados 0.2.0

Versión basada en la revisión a0ac81b248a0b753f484fdb7aa0e64f50af0f6a0 de
market-research-models. Esta distribución incluye el código necesario para
ejecutar la versión completa, la configuración, las pruebas y la documentación.
Los datos y las fuentes tipográficas deben aportarse por separado.

## Uso

Desde la carpeta del proyecto, en un entorno aislado con Python 3.11 o 3.12,
instalar las dependencias y verificar las pruebas antes de usar datos reales.

    python -m pip install -e ".[reports]"
    python -m unittest discover -s tests -v

En un entorno con dependencias ya disponibles también se puede añadir src
a PYTHONPATH. Las rutas de los ejemplos son locales. Los parámetros de fecha
deben sustituirse por la fecha exclusiva de corte y la última sesión completa
confirmada para el mercado correspondiente.

    python -m market_models.sectors --prices private/eur.csv --config config/sectors.json --asof AAAA-MM-DD --previous private/selection.json --expected-close AAAA-MM-DD --charts
    python -m market_models backtest --prices private/eur.csv --config config/ucits.json --asof AAAA-MM-DD --capital 3000
    python -m market_models backtest --prices private/crypto.csv --config config/crypto.json --asof AAAA-MM-DD --capital 300

Para actualizar el análisis sin rotación se añade `--review` al primer comando.
La decisión requiere una cobertura suficiente y un estado semanal verificado.
Solo el proceso privado de publicación puede actualizar el estado persistente.
Los importes son supuestos de ejemplo.

## Cambios de análisis

- Ridge aprende el retorno desde la ejecución diferida y excluye las etiquetas
  que terminan en la fecha del ajuste o después.
- La asignación limita el riesgo con volatilidad reciente y ponderada. La caja
  se capitaliza únicamente en intervalos transcurridos.
- Las comparaciones netas incluyen bloques de 63 intervalos y un escenario de
  costes dobles con la misma referencia.
- El radar conserva las reglas de puntuación y añade amplitud, distancia a la
  media, persistencia y controles para impedir rotaciones por datos incompletos.

## Edición

Ver docs/NEWSLETTER.md para el resumen, las tablas adaptables, los saltos de
página y las fuentes locales. Ver docs/SECTOR_REPORTS.md para las dos figuras
y la distinción entre fecha de decisión y último cierre observado.

Los resultados previos a esta versión y los de esta versión pueden diferir por
los ajustes de cálculo. Solo es válida una comparación con las mismas entradas
y fechas. Las pruebas sobre series sintéticas no demuestran rentabilidad.
