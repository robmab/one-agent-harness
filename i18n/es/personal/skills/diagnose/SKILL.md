---
name: diagnose
description: "Depurar buscando la causa raíz antes de tocar nada: reproducir, seguir el dato por las capas de la aplicación y una hipótesis cada vez. Use when: un bug, un error o traza, algo que no funciona, sale vacío o se comporta raro, un error de instalación o del entorno (pip, venv, DLL, intérprete), una herramienta que falta o no conecta, o un arreglo anterior no ha funcionado; también un control que se ve mal o una opción que no debería estar, y un ticket que nadie consigue reproducir; antes de proponer ningún arreglo."
---

# Depuración sistemática

> **CONCEPTO:** sin causa raíz no hay arreglo. Parchear el síntoma es un fallo aunque desaparezca; sin esto, el agente apila suposiciones y al tercer intento ha roto otra cosa.

> **PLANTILLA · FILL-IN** cada apartado. Ejemplo completo: [examples/skills/diagnose](../../../examples/skills/diagnose/SKILL.md). Cuando esté relleno, borra este bloque.

**Primero, la zona** que diste al leer el bug (si no la has dicho, dila ahora). Sin causa no hay arreglo en ninguna; lo que cambia es cuánto hay que demostrar:

| Si sale mal, duele… | Qué exiges |
|---|---|
| Casi nada | La causa, vista y dicha en una frase |
| Molesto | Reproducirlo y enseñar la causa |
| Caro | Lo anterior, qué dato del caso explica y una prueba escrita antes de arreglar |
| Irreversible | Lo mismo, cómo se vuelve atrás, y el arreglo espera el sí del usuario |

## 1. Investigar

| Capa | Cómo mirarla |
|---|---|
| <!-- FILL-IN: p. ej. Base de datos --> | <!-- p. ej. una consulta de solo lectura --> |
| <!-- FILL-IN: p. ej. API --> | <!-- p. ej. la respuesta en la pestaña Red --> |

<!-- FILL-IN: antes de las capas, p. ej.: leer el error entero, reproducirlo, mirar qué ha cambiado (git log) y preguntar antes de cambiar un campo que nombra el ticket y no existe. -->

## 2. Comparar con algo que funciona
<!-- FILL-IN: p. ej. buscar algo parecido en el repo que funcione y apuntar todas las diferencias. -->

## 3. Una hipótesis cada vez
<!-- FILL-IN: p. ej. "creo que es X porque Y", probado con el cambio más pequeño; antes de llamarlo el bug, qué dato del caso explica. -->

## 4. Arreglar
<!-- FILL-IN: p. ej. un solo cambio y en el origen; si el proyecto tiene tests, la reproducción se queda como test de regresión; tras 3 arreglos fallidos, parar y replantear. -->

## Trampas del proyecto
<!-- FILL-IN: lo que aquí falla en silencio (caché, datos, un server que se queda caído…). -->

## Señales de alarma
<!-- FILL-IN: 2-3. P. ej.: "pruebo a cambiar X a ver"; varios cambios a la vez. -->
