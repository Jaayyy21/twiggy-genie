import { Suspense } from "react";

type MenuCounts = { restaurants: number; dishes: number };

async function fetchMenuCounts(): Promise<MenuCounts | null> {
  try {
    // The free backend can take about a minute to wake up, hence the long timeout.
    const response = await fetch(`${process.env.API_URL}/health/db`, {
      signal: AbortSignal.timeout(55_000),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

async function BackendStatus() {
  const counts = await fetchMenuCounts();
  if (!counts) return <p role="alert">The kitchen is not answering. Please try again.</p>;
  return (
    <p>
      Connected: {counts.restaurants} restaurants, {counts.dishes} dishes.
    </p>
  );
}

export default function Home() {
  return (
    <main className="mx-auto flex max-w-xl flex-1 flex-col justify-center gap-4 p-6">
      <h1 className="text-4xl font-semibold">Twiggy Genie</h1>
      <p>Order food by chatting. Safe for your diet, allergies and budget.</p>
      <Suspense fallback={<p>Waking up the kitchen…</p>}>
        <BackendStatus />
      </Suspense>
    </main>
  );
}
