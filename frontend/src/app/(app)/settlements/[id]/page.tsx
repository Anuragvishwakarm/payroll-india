"use client";

import { useParams } from "next/navigation";
import { SettlementDetail } from "@/components/settlement-detail";

export default function SettlementPage() {
  const { id } = useParams<{ id: string }>();
  return <SettlementDetail key={id} id={id} />;
}