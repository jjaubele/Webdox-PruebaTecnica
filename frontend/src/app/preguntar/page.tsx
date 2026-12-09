import type { Metadata } from "next";
import { PageHeader } from "@/components/ui";
import { Chat } from "./chat";

export const metadata: Metadata = { title: "Pregúntale a los datos" };

export default function Page() {
  return (
    <>
      <PageHeader
        title="Pregúntale a los datos"
        lead="Haz una pregunta en lenguaje natural. El modelo no responde de memoria: consulta las mismas métricas del dashboard con herramientas, y debajo de cada respuesta se ve qué consultó."
      />
      <Chat />
    </>
  );
}
