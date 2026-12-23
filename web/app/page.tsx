import Link from "next/link";
import { DemoButton } from "./ui/demo-button";

export default function Home() {
  return (
    <main className="mx-auto grid w-full max-w-5xl flex-1 items-center gap-10 px-4 py-10 md:grid-cols-2">
      <div className="space-y-5">
        <h1 className="font-display text-5xl leading-tight font-bold text-balance">
          Say what you feel like eating.
        </h1>
        <p className="max-w-prose text-lg">
          Genie finds a dish that fits your diet, allergies and budget, shows you the bill, and
          orders only after you say yes.
        </p>
        <div className="flex flex-wrap items-start gap-3">
          <DemoButton />
          <Link href="/signup" className="button-quiet px-5 py-2 text-lg">
            Create an account
          </Link>
        </div>
        <p className="text-sm text-leaf-700">
          The demo is a vegetarian in Bengaluru with a peanut allergy and a ₹500 budget. No real
          food is delivered.
        </p>
      </div>
      <figure className="space-y-3" aria-label="An example chat">
        <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-leaf-700 px-4 py-2 text-white">
          something spicy under ₹300, in 30 minutes
        </p>
        <p className="card w-fit max-w-[85%] rounded-bl-sm py-2">
          A spicy dosa fits, and it has no peanuts.
        </p>
        <div className="slip w-72 max-w-full">
          <p className="font-display text-xl font-bold">Order preview</p>
          <p className="flex justify-between">
            <span>1 × Mysore Masala Dosa</span>
            <span>₹272</span>
          </p>
          <p className="mt-2 border-t border-dashed border-leaf-900 pt-2 font-semibold">
            Shall I order it?
          </p>
        </div>
      </figure>
    </main>
  );
}
