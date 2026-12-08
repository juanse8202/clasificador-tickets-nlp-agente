# Extractos saneados de ejecución

Los extractos siguientes corresponden a eventos JSONL observados en `artifacts/agent/events.jsonl`, excepto el caso 5, que procede del JSONL temporal inspeccionado por la prueba automatizada. Se conservaron ruta, ejecución de herramienta, resultado necesario y resolución humana. Se retiraron texto libre de razonamiento, identificadores de sesión y traza, hashes y marcas de tiempo.

## 1. Solicitud válida y aclaración

La sesión pidió detalles antes de clasificar. Con la aclaración del cliente, ejecutó el clasificador y quedó pendiente de revisión. La persona aprobó la sugerencia.

```json
{"route":"ask","tools":[{"name":"classify_ticket","executed":false,"result":null}],"error":null}
{"route":"handoff","tools":[{"name":"classify_ticket","executed":true,"result":{"label":"Soporte TI","probabilities":{"Soporte TI":0.9890}}}],"error":null}
{"route":"human_review","human_resolution":"approve","area":"Soporte TI","error":null}
```

## 2. Derivación explícita

```json
{"route":"handoff","tools":[{"name":"classify_ticket","executed":false,"result":null}],"error":null}
```

## 3. Solicitud incompleta

```json
{"route":"ask","tools":[{"name":"classify_ticket","executed":false,"result":null}],"error":null}
```

## 4. Fuera de alcance

```json
{"route":"out_of_scope","tools":[{"name":"classify_ticket","executed":false,"result":null}],"error":null}
```

## 5. Fallo del clasificador

La prueba sustituye `predict_message` por una función que lanza `RuntimeError`. El siguiente extracto muestra únicamente los campos que la prueba lee del JSONL temporal; la prueba confirma también que el mensaje entregado al cliente no contiene el detalle interno.

```json
{"route":"handoff","reason":"fallo_modelo_o_herramienta","tools":[{"name":"classify_ticket","executed":true,"result":null}],"error":"RuntimeError"}
```

El resultado de terminal de esa ejecución está en [06-fallo-clasificador-prueba.md](06-fallo-clasificador-prueba.md).
