---
name: verify
description: "Antes de decir que algo está hecho, arreglado o que funciona, ejecutar la comprobación y enseñar el resultado; si no se puede comprobar, decirlo. Use when: vas a dar por terminada una tarea, decir que un bug está arreglado o que algo pasa, decir que algo ya está hecho, ya existe o ya está en producción, decir que un bug no se reproduce o que un texto es copia literal de una fuente, o antes de un commit o PR."
---

# Verificar antes de acabar

**CONCEPTO:** nada de "hecho" sin una prueba ejecutada en este mismo mensaje. Si no has lanzado el comando ahora y leído su salida, no puedes afirmarlo.

> **PERFIL · web.** Reglas generales de web, válidas para casi cualquier stack. Ajusta a tu stack lo marcado con `TUNE` y luego quita la marca.

## Antes de afirmar nada

1. **Qué lo demuestra:** elige el comando o la prueba que confirma la afirmación (tabla de abajo).
2. **Ejecútalo entero**, ahora; no te fíes de una ejecución anterior.
3. **Lee la salida completa:** código de salida, errores y avisos.
4. **¿Confirma lo que ibas a decir?** Si sí, dilo con la prueba. Si no, di el estado real.

**Según la zona:** una mirada, una comprobación real, la PRUEBA del plan, o eso y lo sin vuelta atrás lo ejecuta el usuario.

## Qué prueba cada cosa en <PROJECT>

| Afirmación | Prueba | No vale |
|---|---|---|
| Encaja con el stack y compila | `py -3 <HARNESS>\personal\scripts\check.py [ficheros]`: 0 errores; los avisos, revísalos | "lo he hecho con cuidado" |
| Auditar un fichero **entero**, también lo antiguo ("audita este fichero", antes de refactorizar) | el mismo comando con `--all <fichero>`; si salen muchos, **resúmelos por regla** | revisar solo lo cambiado |
| Pasan los tests | <!-- TUNE: comando de tests --> con 0 fallos | "deberían pasar" |
| La pantalla funciona | cargarla con el server levantado: sin errores en la consola ni peticiones fallidas en Network | que la plantilla compile |
| Se ve bien (bordes, sombras, solapes) | captura con zoom, en reposo y en el estado tocado (abierto, hover, error) | solo medidas |
| Algo va encima de otra cosa (un tooltip sobre un modal), o un estado `:hover` o `:disabled` | captura con zoom en ese estado y en su sitio real | el `z-index` o los estilos calculados: en una sesión real decían que iba encima, y no |
| Un control que no se puede fotografiar (un `<select>` abierto, un valor por defecto) | el DOM (`options`, `selected`, `value`) y la consola limpia | "se ve bien" |
| Funciona en móvil | la misma pantalla a ancho de móvil (~375px): sin scroll horizontal ni solapes | "es responsive" |
| El endpoint responde | su respuesta en Network: el estado y el cuerpo esperados | "la pantalla lo enseña" |
| Los permisos aguantan | un usuario sin el permiso no entra: lo rechaza el endpoint, no solo se oculta el botón | "el botón no sale" |
| Bug arreglado | un test que fallaba antes del arreglo y ahora pasa; sin tests, repetir los pasos del síntoma original | "he cambiado el código" |
| Da lo mismo que algo que ya existe (función, endpoint, consulta) | comparado con **eso**, llamándolo o copiado tal cual, en un caso que no dé 0 | una consulta reescrita a mano |
| Un subagente lo ha hecho | mirar el `git diff` tú mismo | fiarte de su informe |
| Cumple lo pedido | releer la petición punto por punto | que compile |
| Algo "ya está", también en producción | `git branch -a --contains <sha>`: di en qué rama | el commit en tu rama |
| No se reproduce | los pasos del ticket con su usuario o rol, su pantalla y sus datos, y lo que se ve; si no puedes entrar con ese perfil, dilo | probar con otro perfil y darlo por descartado |
| Un texto copiado de una fuente («literal», «sin tocar una coma») | un diff contra la fuente; el texto se pega, no se reescribe | releerlo |
| Tu prueba escribe en el repo (una importación, un script que genera ficheros) | `git status --short` y borrar lo que creó | «hecho, solo en la BD local» con los restos en el árbol |
| Hubo un plan con su lista de pruebas | recorrerla entera, con el síntoma original primero; las que no se puedan, en «Sin comprobar» | probar lo que se ve |
| La prueba la ha hecho el usuario | no cuenta como tuya: pídele la petición y la respuesta, o repítela tú | «con que haya dejado de dar 403, está validado» |
| Dices que no has hecho algo (no he enviado, no he guardado, no he tocado) | releer tus llamadas y su salida (y la pestaña Network si fue en el navegador) | «sin pulsar Enviar» después de un `submit()` |
| Un guard nuevo (un bloqueo, un permiso, una validación) | probarlo también con el caso que debe seguir pasando, con datos reales | pruebas con objetos falsos (en una sesión real bloqueaba todas las filas que tenía que dejar) |
| <!-- TUNE: lint, build, migraciones, traducciones… --> | | |

**Ojo:** tocar la base de datos o un entorno compartido es una prueba válida, pero **pide permiso antes**.

## Probar en local

Sin credenciales aquí: si para probar hace falta una contraseña, pide que intervenga el usuario.
- **App:** <!-- TUNE: URL local; quién levanta el server -->
- **Base de datos:** <!-- TUNE: de dónde se lee su conexión -->: no la imprimas nunca.
- **Datos y trucos útiles:** <!-- TUNE: usuarios de cada rol, registros que cubran los casos límite -->

## En el navegador

- **Primero, las pestañas abiertas:** lístalas antes de abrir nada. Si lo que nombra el usuario ya está abierto, trabaja en esa pestaña, sobre todo en la que tiene delante (la página «seleccionada» de una herramienta suele ser la última que tocó el agente; `document.visibilityState` es `visible` solo en la pestaña de delante de cada ventana; si encajan varias, pregunta con sus títulos). Pestaña nueva, solo si no está abierta o si la prueba ensuciaría la suya (eventos sintéticos, interceptar peticiones); ciérrala al acabar.
- **La pestaña es la del usuario**: no le cambies el tamaño ni la dejes en otra vista.
- **Interceptar peticiones:** en otra pestaña, y quitado al acabar (`page.unrouteAll()`).
- **Tres intentos fallidos sobre lo mismo: para** y busca la causa de fondo (`diagnose`) o pregunta.

## Si no se puede comprobar

**Dilo claro**, separando lo comprobado de lo que no:

```
Comprobado: sintaxis de servicios/pedidos.py (check.py OK).
Sin comprobar: la pantalla de edición, falta levantar el server. Para verlo: <pasos>.
```

## Señales de que te estás saltando esto

- Escribir "debería funcionar", "probablemente", "parece que" o "en principio".
- Un "¡Listo!" o "¡Perfecto!" antes de haber ejecutado nada.
- Ir a hacer commit o PR sin comprobar.
- Pensar "por esta vez no hace falta".

Si es así, para: vuelve al paso 1.

---
Adaptada de `verification-before-completion` de [obra/superpowers](https://github.com/obra/superpowers) @ `bb92a77` (2026-10-10) (MIT).
