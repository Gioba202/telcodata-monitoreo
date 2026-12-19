# Cómo contribuir

1. Toda falla o mejora parte como incidencia (issue) con la plantilla «Falla de monitoreo»:
   evidencia, impacto en el servicio y criterio de cierre.
2. El trabajo se hace en una rama creada desde `main` con el número de la incidencia:
   `feature/<n>-<descripcion>` o `fix/<n>-<descripcion>`. En `main` no se hace push directo.
3. Commits pequeños que citan la incidencia (`refs #1`).
4. El pull request usa la plantilla del repositorio: qué cambia, cómo se probó (evidencia de
   Google Colab con fecha y hora), riesgos y `Closes #<n>`.
5. Para integrar se necesita al menos una aprobación de otro técnico y la prueba en verde;
   las observaciones se corrigen en la misma rama.
6. Se integra con squash merge; la rama se elimina y la incidencia se cierra sola.
