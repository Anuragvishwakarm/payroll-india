"use client";

import { useParams } from "next/navigation";
import { StructureDetail } from "@/components/structure-detail";

export default function StructurePage() {
  const { id } = useParams<{ id: string }>();
  return <StructureDetail key={id} id={id} />;
}