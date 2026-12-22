import { NextResponse } from "next/server";

const backendBaseUrl = process.env.TEMPEST_BACKEND_BASE_URL ?? "http://127.0.0.1:8000";

export async function GET(request: Request) {
  const params = new URLSearchParams({ hours: "24" });
  const source = new URL(request.url).searchParams.get("source");
  if (source) {
    params.set("source", source);
  }

  try {
    const response = await fetch(`${backendBaseUrl}/room?${params}`, { cache: "no-store" });

    if (!response.ok) {
      return NextResponse.json(
        { error: "Backend room endpoint returned an error." },
        { status: 502 },
      );
    }

    return NextResponse.json(await response.json());
  } catch {
    return NextResponse.json({ error: "Backend room endpoint is unavailable." }, { status: 502 });
  }
}
