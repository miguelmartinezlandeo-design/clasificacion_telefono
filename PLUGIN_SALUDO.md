# Plugin de saludo

Este plugin muestra un saludo al abrir OpenCode en este proyecto. El mensaje depende de la hora local:

- **Buenos días:** de 06:00 a 11:59.
- **Buenas tardes:** de 12:00 a 19:59.
- **Buenas noches:** de 20:00 a 05:59.

El plugin espera seis segundos para que la interfaz TUI termine de conectarse. Si todavía no acepta el aviso, vuelve a intentarlo una vez por segundo (hasta diez intentos). El aviso dura doce segundos.

## Ubicación

El archivo está en:

```text
.opencode/plugins/saludo.ts
```

Debe estar directamente dentro de `plugins`. OpenCode lo detecta automáticamente como plugin local del proyecto.

## Cómo comprobarlo

Desde la carpeta del proyecto, ejecuta:

```bash
opencode debug config
```

En la configuración debe aparecer `saludo.ts` en la lista de plugins. Si OpenCode ya estaba abierto cuando cambió el archivo, ciérralo por completo y vuelve a iniciarlo para ver el saludo.
