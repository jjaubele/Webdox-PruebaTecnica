import type { Metadata } from "next";
import { Suspense } from "react";
import { ApiErrorNotice, PageHeader, Skeleton } from "@/components/ui";
import { api, load } from "@/lib/api";
import { ClassifyForm } from "./classify-form";

export const metadata: Metadata = { title: "Clasificar reunión" };

export default function Page() {
  return (
    <>
      <PageHeader
        title="Clasificar una reunión nueva"
        lead="Pega la transcripción de una reunión y el mismo modelo y prompt que clasificaron el dataset devuelven las categorías, con la cita que respalda cada una."
      />
      <Suspense fallback={<Skeleton className="h-[480px]" />}>
        <Form />
      </Suspense>
    </>
  );
}

async function Form() {
  const categories = await load(api.categories());
  if (!categories.ok) return <ApiErrorNotice error={categories.error} />;
  return <ClassifyForm categories={categories.data} />;
}
