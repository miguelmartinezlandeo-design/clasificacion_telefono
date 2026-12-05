import type { Plugin } from "@opencode-ai/plugin"

const Saludo: Plugin = async ({ client, directory }) => {
  const hora = new Date().getHours()

  const mensaje =
    hora >= 6 && hora < 12
      ? "Buenos días"
      : hora >= 12 && hora < 20
        ? "Buenas tardes"
        : "Buenas noches"

  let disposed = false
  let intentos = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let ultimoError: unknown
  const maxIntentos = 10

  const mostrarSaludo = async () => {
    intentos += 1

    try {
      const resultado = await client.tui.showToast({
        query: { directory },
        body: {
          title: "Saludo",
          message: mensaje,
          variant: "info",
          duration: 12000,
        },
      })

      if (resultado.data === true || disposed) return
      if (resultado.error) ultimoError = resultado.error
    } catch (error) {
      ultimoError = error
    }

    if (disposed) return
    if (intentos >= maxIntentos) {
      console.error(
        "No se pudo mostrar el saludo en OpenCode:",
        ultimoError ?? "OpenCode no aceptó el aviso",
      )
      return
    }

    timer = setTimeout(() => void mostrarSaludo(), 1000)
  }

  // La TUI tarda unos segundos en conectarse; antes de eso el servidor puede
  // aceptar el aviso aunque todavía no haya una interfaz que lo muestre.
  timer = setTimeout(() => void mostrarSaludo(), 6000)

  return {
    dispose: async () => {
      disposed = true
      if (timer) clearTimeout(timer)
    },
  }
}

export default Saludo
