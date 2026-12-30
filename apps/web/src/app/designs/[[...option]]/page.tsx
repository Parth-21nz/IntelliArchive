import { notFound } from "next/navigation";
import { Comparison } from "../comparison";
import { Preview } from "../preview";
import { designs, isDesign } from "../study";
import "../base.css";
import "../folio.css";
import "../signal.css";
import "../studio.css";

export const metadata = {
  title: "IntelliArchive · Study workspace designs",
  description:
    "Compare three ways to read notes, study by subject and check sources in IntelliArchive.",
  robots: { index: false, follow: false },
  other: { "site-kind": "software", "page-type": "software" },
};

export function generateStaticParams() {
  return [{ option: [] }, ...designs.map(({ id }) => ({ option: [id] }))];
}

export default async function Designs({
  params,
}: {
  params: Promise<{ option?: string[] }>;
}) {
  const { option = [] } = await params;
  if (!option.length) return <Comparison />;
  const design = option[0];
  if (option.length > 1 || !isDesign(design)) notFound();
  return <Preview initial={design} />;
}
