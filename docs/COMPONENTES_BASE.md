# Procedencia del backend y frontend

Este repositorio individual contiene copias de los componentes compartidos. Se eliminaron únicamente los directorios `.git` de las copias para que Git de la raíz pueda versionar sus archivos. Los repositorios originales locales permanecen como hermanos de este proyecto y conservan sus historiales.

| Componente | Origen | Commit base copiado | Fecha del commit |
|---|---|---|---|
| Backend | [topicos-proyecto/clasificador-backend](https://github.com/topicos-proyecto/clasificador-backend) | [`658ed19758374fdd4e5978aee73ddf64e4937b5d`](https://github.com/topicos-proyecto/clasificador-backend/commit/658ed19758374fdd4e5978aee73ddf64e4937b5d) | 2026-11-02 |
| Frontend | [topicos-proyecto/clasificador-frontend](https://github.com/topicos-proyecto/clasificador-frontend) | [`0bf7a6eb6f65e3cc639b04ca5e832e4168ba4abf`](https://github.com/topicos-proyecto/clasificador-frontend/commit/0bf7a6eb6f65e3cc639b04ca5e832e4168ba4abf) | 2026-11-02 |

Los commits base se leyeron de los repositorios originales locales, que estaban limpios. Se compararon los archivos de las copias con esos repositorios excluyendo `.git`, `node_modules`, `dist` y `build`; no se encontraron archivos faltantes, adicionales ni diferencias de contenido en esa comparación.

## Cómo conservar la procedencia

- Mantener los repositorios originales locales mientras se necesite consultar su historia completa.
- Al actualizar una copia desde el equipo, anotar en esta tabla el nuevo SHA completo, fecha y cualquier modificación local incluida.
- No atribuir a una persona los commits históricos del componente por el hecho de copiarlo. Los cambios nuevos en este repositorio se atribuyen a sus commits reales; la tabla identifica el código base.
- Para recuperar la historia completa en otro equipo, clonar los repositorios de origen usando los enlaces de la tabla. La historia no está incluida en las copias monorepo.
