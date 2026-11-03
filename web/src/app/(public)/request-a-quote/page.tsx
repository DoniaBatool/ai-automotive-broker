import type { Metadata } from "next"
import { PublicIntake } from "./public-intake"

export const metadata: Metadata = {
  title: "Request a vehicle quote",
  description: "Tell us the car you want; we ask our dealer network for their best price.",
}

export default function RequestAQuotePage() {
  return (
    <main className="min-h-dvh bg-background">
      <div className="bg-sidebar text-white">
        <div className="mx-auto max-w-3xl px-4 py-10 sm:py-14">
          <p className="text-sm font-medium tracking-wide text-sky-300 uppercase">Automotive Broker</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">Get the best price on your next car</h1>
          <p className="mt-3 max-w-xl text-slate-300">
            Tell us what you are looking for. We send your request to our dealer network and come back with the best
            valid offer.
          </p>
        </div>
      </div>
      <div className="mx-auto max-w-3xl px-4 py-8">
        <div className="rise-in rounded-xl border bg-card p-5 shadow-sm sm:p-8">
          <PublicIntake />
        </div>
      </div>
    </main>
  )
}
