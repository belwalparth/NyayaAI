import Home from "@/components/Home";
export default async function Page({
  searchParams,
}: {
  searchParams: Promise<{ chat?: string }>;
}) {
  const params = await searchParams;
  return <Home initialOpen={params.chat === "1"} />;
}
