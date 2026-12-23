import { Suspense } from "react";
import { SignedIn } from "../../ui/signed-in";
import { Menu } from "./menu";

async function MenuFor({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <Menu id={id} />;
}

export default function RestaurantPage({ params }: PageProps<"/restaurants/[id]">) {
  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-8">
      <Suspense fallback={<p>Loading the menu…</p>}>
        <SignedIn>
          <MenuFor params={params} />
        </SignedIn>
      </Suspense>
    </main>
  );
}
