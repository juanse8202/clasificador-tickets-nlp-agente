# Evidencia: fallo del servicio de predicción

Prueba determinista: `predict_message` se sustituye por una función que lanza `RuntimeError`; se verifica que el agente derive el caso, no muestre el detalle interno y registre el error.

```powershell
python -m pytest tests/test_agent.py::test_classifier_failure_hands_off_and_logs_error -q
```

Resultado observado en la terminal:

```text
. [100%]
1 passed, 1 warning in 5.73s
```

El aviso es una advertencia deprecada de importación de Click desde spaCy. La prueba también comprueba en el registro JSONL el motivo `fallo_modelo_o_herramienta`, el tipo `RuntimeError` y `executed: true`.

## Registro JSONL verificado

La prueba escribe este evento en un archivo temporal, lo lee y comprueba sus campos. El extracto muestra los campos verificados; el directorio temporal lo administra pytest y no se conserva tras la ejecución.

```json
{"route":"handoff","reason":"fallo_modelo_o_herramienta","tools":[{"name":"classify_ticket","executed":true,"result":null}],"error":"RuntimeError"}
```
