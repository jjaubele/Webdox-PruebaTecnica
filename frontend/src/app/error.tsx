"use client";

import { useEffect } from "react";

export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div role="alert" className="max-w-xl rounded-lg bg-surface p-6 shadow-[0_0_0_1px_var(--color-hairline)]">
      <h1 className="text-lg font-semibold">Algo falló al mostrar esta vista</h1>
      <p className="mt-2 text-sm text-ink-2">
        Es un error inesperado de la aplicación, no de tus datos. Puedes reintentar; si se repite,
        revisa los registros del servidor.
      </p>
      <button
        type="button"
        onClick={() => retry()}
        className="mt-4 rounded-md bg-series px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-500"
      >
        Reintentar
      </button>
    </div>
  );
}
