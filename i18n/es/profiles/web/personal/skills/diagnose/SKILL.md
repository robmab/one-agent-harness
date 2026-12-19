---
name: diagnose
description: "Depurar buscando la causa raíz antes de tocar nada: reproducir, seguir el dato por las capas de la aplicación y una hipótesis cada vez. Use when: un bug, un error o traza, algo que no funciona, sale vacío o se comporta raro, un error de instalación o del entorno (pip, venv, DLL, intérprete), una herramienta que falta o no conecta, o un arreglo anterior no ha funcionado; también un control que se ve mal o una opción que no debería estar, y un ticket que nadie consigue reproducir; antes de proponer ningún arreglo."
---

# Depuración sistemática

**CONCEPTO:** sin causa raíz no hay arreglo. Parchear el síntoma es fallar, aunque desaparezca.

> **PERFIL · web.** Reglas generales de web, válidas para casi cualquier stack. Ajusta a tu stack lo marcado con `TUNE` y luego quita la marca.

**Primero, la zona** que diste al leer el bug (si no la has dicho, dila ahora). Sin causa no hay arreglo en ninguna; lo que cambia es cuánto hay que demostrar:

| Si sale mal, duele… | Qué exiges |
|---|---|
| Casi nada | La causa, vista y dicha en una frase |
| Molesto | Reproducirlo y enseñar la causa |
| Caro | Lo anterior, qué dato del caso explica y una prueba escrita antes de arreglar |
| Irreversible | Lo mismo, cómo se vuelve atrás, y el arreglo espera el sí del usuario |

## 1. Investigar (antes de proponer nada)

- **Lee el error entero:** la traza del servidor, la consola del navegador y la pestaña Network. La línea y el fichero suelen dar la respuesta.
- **Si el ticket nombra un campo o una tabla que no existe con ese nombre**, pregúntale al usuario antes de elegir el que parece equivalente: si se refería a otro, el arreglo no cambia nada.
- **Reprodúcelo:** pasos exactos, con qué usuario y con qué datos. Si no se reproduce, recoge más datos; no adivines. **No lo descartes sin probar con el rol y la pantalla del ticket**; si no puedes entrar con ese perfil, dilo por escrito. **Si el síntoma está en un control** (select, radio, checkbox), copia su `outerHTML` y sus opciones antes de proponer nada: el mensaje de error es solo el síntoma.
- **Mira qué ha cambiado:** `git log`, `git diff`, `git log -S "texto"` para ver cuándo entró algo.
- **Sigue el dato por las capas** hasta ver dónde se tuerce:

| Capa | Cómo mirarla |
|---|---|
| Base de datos | query de **solo lectura** |
| Modelo / servicio | lo que devuelve: print o log temporal |
| Endpoint / controlador | estado y cuerpo de la respuesta en Network |
| Plantilla | el HTML ya renderizado (ver código fuente), no la plantilla |
| Frontend | `console.log` y la consola |
| Estilos | los estilos calculados en las devtools: qué regla gana |

## 2. Comparar con algo que funciona

Busca en el repo algo parecido que sí vaya. Apunta **todas** las diferencias, aunque parezcan tontas.

## 3. Una hipótesis cada vez

- Escríbela: "creo que es X porque Y".
- Pruébala con el cambio **mínimo**, una sola variable.
- Si no es eso, hipótesis nueva; no amontones arreglos encima.
- **Antes de decir «es el bug», di qué dato del caso explica.** Si no explica ninguno, es un fallo aparte: que exista en el código no lo convierte en la causa.
- Si no lo entiendes, dilo: "no entiendo X".

## 4. Arreglar

- **Antes, ten la reproducción a mano.** Mejor un test, si se puede, pero vale una lista de pasos, un script o una query para ver el fallo y luego ver que ya no está.
- **Un solo cambio, en el origen.** Nada de "de paso arreglo esto otro".
- **Comprueba con `verify`** y quita los print y logs temporales.
- **Si llevas 3 arreglos fallidos, para.** Seguramente el problema es de diseño, no de la línea. Explícalo y se decide antes de un cuarto intento.

## Trampas típicas

- **Nada de escrituras sin permiso** en la base de datos ni en entornos compartidos.
- **Caché:** el navegador cachea JS y CSS; recarga con Ctrl+F5 antes de dar por malo un cambio.
- **Datos:** si la BD de desarrollo es copia de producción o de un cliente, el fallo puede depender de esos datos. Prueba con otros.
- **Silencios:** un server con recarga automática puede quedarse caído tras un error de importación; mira su consola.
- **Los editores genéricos también escriben** (un panel de administración, una pantalla CRUD): míralos antes de decir que ningún código escribe ese dato; con una columna JSON pueden mandar texto.
- **Un síntoma que viene de un vídeo o una captura:** no deduzcas a ojo dónde cae un clic. Mídelo en la app (`getBoundingClientRect`, `elementFromPoint`) o déjalo como duda, fuera del plan (en una sesión real, 18 minutos tras una causa falsa).
- **Zona horaria y codificación:** fechas desplazadas unas horas o tildes rotas; mira la configuración del servidor y de la BD.
<!-- TUNE: dónde se ven los logs del backend; librerías que fallan en silencio; ficheros que se procesan antes de servirse. -->

## Señales de que te estás saltando esto

- "Pruebo a cambiar X a ver si va."
- "Seguramente es X", sin haberlo visto.
- Varios cambios a la vez y "a ver si ahora".
- Una lista de arreglos sin haber investigado.
- "Un intento más" cuando ya llevas dos.

Si te pillas en una, vuelve al paso 1.

---
Adaptada de `systematic-debugging` de [obra/superpowers](https://github.com/obra/superpowers) @ `bb92a77` (2026-10-10) (MIT).
