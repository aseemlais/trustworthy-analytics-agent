import Dashboard from "./dashboard";

export const metadata = {
  title: "Control Room | Trustworthy",
  robots: { index: false },
};

export default async function ControlRoom({
  searchParams,
}: {
  searchParams: Promise<{ run?: string }>;
}) {
  const { run } = await searchParams;
  return <Dashboard initial={typeof run === "string" ? run : ""} />;
}
