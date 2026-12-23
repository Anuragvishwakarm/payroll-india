"use client";

import { useParams } from "next/navigation";
import { RunDetail } from "@/components/run-detail";

export default function PayrollRunPage() {
  const { id } = useParams<{ id: string }>();
  return <RunDetail key={id} id={id} />;
}