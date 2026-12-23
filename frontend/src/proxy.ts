import { NextResponse, type NextRequest } from "next/server";
import { REFRESH_COOKIE } from "@/lib/cookie-names";

// Pages need a session cookie; /login, /api and static files are excluded.
// Real authorization is always done by Django; this only avoids a flash of the app.
export function proxy(request: NextRequest) {
  if (!request.cookies.has(REFRESH_COOKIE)) {
    const url = request.nextUrl.clone();
    url.pathname = "/login";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next|login|forgot-password|reset-password|.*\\..*).*)"],
};
