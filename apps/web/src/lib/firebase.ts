"use client";

import { getApps, initializeApp, type FirebaseApp } from "firebase/app";
import { getAnalytics, isSupported } from "firebase/analytics";
import {
  createUserWithEmailAndPassword,
  getAuth,
  getMultiFactorResolver,
  GoogleAuthProvider,
  multiFactor,
  onAuthStateChanged,
  PhoneAuthProvider,
  PhoneMultiFactorGenerator,
  RecaptchaVerifier,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithCredential,
  signInWithEmailAndPassword,
  signInWithPhoneNumber,
  signInWithPopup,
  signOut,
  updateProfile,
  type Auth,
  type ConfirmationResult,
  type MultiFactorError,
  type MultiFactorInfo,
  type MultiFactorResolver,
  type MultiFactorSession,
  type User,
} from "firebase/auth";

export {
  getMultiFactorResolver,
  multiFactor,
  onAuthStateChanged,
  PhoneAuthProvider,
  PhoneMultiFactorGenerator,
  RecaptchaVerifier,
  signInWithCredential,
  signInWithPhoneNumber,
  signOut,
  type ConfirmationResult,
  type MultiFactorInfo,
  type MultiFactorResolver,
  type MultiFactorSession,
  type User,
};

const firebaseConfig = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY,
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID,
  storageBucket: process.env.NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: process.env.NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID,
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID,
  measurementId: process.env.NEXT_PUBLIC_FIREBASE_MEASUREMENT_ID,
};

const REQUIRED_FIREBASE_ENV_KEYS: Array<{ envKey: string; value: string | undefined }> = [
  { envKey: "NEXT_PUBLIC_FIREBASE_API_KEY", value: firebaseConfig.apiKey },
  { envKey: "NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN", value: firebaseConfig.authDomain },
  { envKey: "NEXT_PUBLIC_FIREBASE_PROJECT_ID", value: firebaseConfig.projectId },
  { envKey: "NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET", value: firebaseConfig.storageBucket },
  { envKey: "NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID", value: firebaseConfig.messagingSenderId },
  { envKey: "NEXT_PUBLIC_FIREBASE_APP_ID", value: firebaseConfig.appId },
];

export function getMissingFirebaseConfigKeys(): string[] {
  return REQUIRED_FIREBASE_ENV_KEYS.filter((item) => !item.value || !item.value.trim()).map((item) => item.envKey);
}

export function isFirebaseConfigured(): boolean {
  return getMissingFirebaseConfigKeys().length === 0;
}

export function getFirebaseProjectId(): string {
  return firebaseConfig.projectId || "";
}

function assertFirebaseConfigured(): void {
  const missing = getMissingFirebaseConfigKeys();
  if (missing.length > 0) {
    throw new Error(`Firebase client is missing required environment variables: ${missing.join(", ")}`);
  }
}

let cachedApp: FirebaseApp | null = null;
let cachedAuth: Auth | null = null;

export function getFirebaseApp(): FirebaseApp {
  assertFirebaseConfigured();
  if (cachedApp) return cachedApp;
  const existing = getApps();
  cachedApp = existing.length > 0 ? existing[0] : initializeApp(firebaseConfig);
  if (typeof window !== "undefined") {
    isSupported()
      .then((ok) => {
        if (ok && cachedApp) getAnalytics(cachedApp);
      })
      .catch(() => {});
  }
  return cachedApp;
}

export function getFirebaseAuth(): Auth {
  if (!cachedAuth) {
    cachedAuth = getAuth(getFirebaseApp());
  }
  return cachedAuth;
}

export function normalizeE164Phone(input: string): string {
  const stripped = input.trim().replace(/[\s\-().]/g, "");
  if (!stripped) return "";
  return stripped.startsWith("+") ? stripped : `+${stripped}`;
}

export function isValidE164Phone(phoneE164: string): boolean {
  return /^\+[1-9]\d{6,14}$/.test(phoneE164);
}

export function getFirebaseErrorCode(err: any): string {
  return typeof err?.code === "string" ? err.code : "";
}

export function mapFirebaseError(err: any): string {
  const code = getFirebaseErrorCode(err);
  const projectHint = firebaseConfig.projectId ? ` (project: ${firebaseConfig.projectId})` : "";
  const map: Record<string, string> = {
    "auth/email-already-in-use": "An account with this email already exists in Firebase.",
    "auth/invalid-email": "Please enter a valid email address.",
    "auth/weak-password": "Password must be at least 6 characters (use 8+ with letters & numbers).",
    "auth/invalid-credential": "Invalid email or password.",
    "auth/user-not-found": "No account found for that email.",
    "auth/wrong-password": "Incorrect password.",
    "auth/too-many-requests": "Too many SMS or sign-in attempts from this device/number. Wait a few minutes and try again.",
    "auth/quota-exceeded": "Firebase SMS quota exceeded for this project. Use a Firebase test phone number in development or upgrade SMS billing.",
    "auth/popup-closed-by-user": "Google sign-in popup was closed before finishing.",
    "auth/popup-blocked": "Browser blocked the sign-in popup. Allow popups for this site.",
    "auth/unauthorized-domain": `This hostname is not authorized for Firebase Auth${projectHint}. Add localhost / 127.0.0.1 in Firebase Console → Authentication → Settings → Authorized domains.`,
    "auth/operation-not-allowed": `Phone OTP sign-in is disabled in Firebase Console${projectHint}. Enable it under Authentication → Sign-in method → Phone (and optionally add test phone numbers for dev).`,
    "auth/missing-phone-number": "Enter your phone number in international E.164 format (e.g. +919876543210).",
    "auth/invalid-phone-number": "Enter a valid phone number in international E.164 format including country code (e.g. +919876543210).",
    "auth/invalid-verification-code": "Invalid 6-digit OTP code. Please check the SMS and try again.",
    "auth/code-expired": "This OTP code has expired. Please request a new SMS code.",
    "auth/session-expired": "The SMS verification session expired. Request a new OTP code to continue.",
    "auth/captcha-check-failed": "reCAPTCHA verification failed or expired. Complete the reCAPTCHA challenge again and retry.",
    "auth/invalid-app-credential": "Firebase could not verify the reCAPTCHA app credential. Ensure this domain is authorized and reCAPTCHA is not blocked by an extension.",
    "auth/app-not-authorized": "This web app is not authorized to use Firebase Authentication. Verify your API key restrictions and Authorized domains.",
    "auth/network-request-failed": "Network error contacting Firebase Authentication. Check your internet connection, firewall, or ad-blocker and try again.",
    "auth/multi-factor-auth-required": "Multi-factor authentication is required. Complete SMS verification to finish signing in.",
    "auth/second-factor-already-in-use": "This phone number is already enrolled as a second factor.",
    "auth/maximum-second-factor-count-exceeded": "Maximum number of enrolled MFA factors reached.",
    "auth/unverified-email": "Verify your email address before enrolling a phone number for MFA.",
    "auth/requires-recent-login": "Please sign out and sign back in before modifying MFA settings.",
    "auth/argument-error": "Invalid authentication parameter provided. Check the phone number format and reCAPTCHA container.",
  };
  return map[code] || err?.message || "Firebase authentication failed.";
}

export async function firebaseSignUpEmail(email: string, password: string, fullName: string) {
  const auth = getFirebaseAuth();
  const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
  if (fullName.trim()) {
    await updateProfile(cred.user, { displayName: fullName.trim() });
  }
  await sendEmailVerification(cred.user).catch(() => {});
  const idToken = await cred.user.getIdToken(true);
  return { user: cred.user, idToken };
}

export async function firebaseSignInEmail(email: string, password: string) {
  const auth = getFirebaseAuth();
  const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
  const idToken = await cred.user.getIdToken(true);
  return { user: cred.user, idToken };
}

export async function firebaseSignInGoogle() {
  const auth = getFirebaseAuth();
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  const cred = await signInWithPopup(auth, provider);
  const idToken = await cred.user.getIdToken(true);
  return { user: cred.user, idToken };
}

export async function firebaseSendResetEmail(email: string) {
  const auth = getFirebaseAuth();
  await sendPasswordResetEmail(auth, email.trim());
}

export async function firebaseResendVerification() {
  const auth = getFirebaseAuth();
  if (auth.currentUser) {
    await sendEmailVerification(auth.currentUser);
  }
}

export interface RecaptchaOptions {
  size?: "invisible" | "normal";
  onSolved?: () => void;
  onExpired?: () => void;
}

export function clearRecaptcha(verifier: RecaptchaVerifier | null | undefined, containerId?: string): void {
  if (verifier) {
    try {
      verifier.clear();
    } catch {
      // ignore if already cleared/unmounted
    }
  }
  if (containerId && typeof document !== "undefined") {
    const el = document.getElementById(containerId);
    if (el) {
      el.innerHTML = "";
    }
  }
}

export async function createPhoneRecaptcha(
  containerId: string,
  options: RecaptchaOptions = {}
): Promise<RecaptchaVerifier> {
  const auth = getFirebaseAuth();
  if (typeof document === "undefined") {
    throw new Error("reCAPTCHA can only be initialized in the browser.");
  }
  const el = document.getElementById(containerId);
  if (!el) {
    throw new Error(`reCAPTCHA container #${containerId} not found.`);
  }
  el.innerHTML = "";

  const verifier = new RecaptchaVerifier(auth, containerId, {
    size: options.size || "normal",
    callback: () => {
      options.onSolved?.();
    },
    "expired-callback": () => {
      options.onExpired?.();
    },
  });

  await verifier.render();
  return verifier;
}

export async function firebaseSendPhoneOtp(
  phoneInput: string,
  verifier: RecaptchaVerifier
): Promise<ConfirmationResult> {
  const phoneE164 = normalizeE164Phone(phoneInput);
  if (!isValidE164Phone(phoneE164)) {
    const err: any = new Error("Enter a valid phone number in international E.164 format (e.g. +919876543210).");
    err.code = "auth/invalid-phone-number";
    throw err;
  }
  const auth = getFirebaseAuth();
  return signInWithPhoneNumber(auth, phoneE164, verifier);
}

export function firebaseGetMfaResolver(err: any): MultiFactorResolver {
  return getMultiFactorResolver(getFirebaseAuth(), err as MultiFactorError);
}

export async function firebaseSendPhoneMfaChallenge(
  hint: MultiFactorInfo,
  session: MultiFactorSession,
  verifier: RecaptchaVerifier
): Promise<string> {
  const auth = getFirebaseAuth();
  const phoneAuthProvider = new PhoneAuthProvider(auth);
  return phoneAuthProvider.verifyPhoneNumber({ multiFactorHint: hint, session }, verifier);
}

export async function firebaseResolvePhoneMfaSignIn(
  resolver: MultiFactorResolver,
  verificationId: string,
  verificationCode: string
) {
  const cred = PhoneAuthProvider.credential(verificationId, verificationCode.trim());
  const assertion = PhoneMultiFactorGenerator.assertion(cred);
  const userCredential = await resolver.resolveSignIn(assertion);
  const idToken = await userCredential.user.getIdToken(true);
  return { user: userCredential.user, idToken };
}

export async function firebaseEnrollPhoneMfaStart(
  phoneInput: string,
  verifier: RecaptchaVerifier
): Promise<string> {
  const phoneE164 = normalizeE164Phone(phoneInput);
  if (!isValidE164Phone(phoneE164)) {
    const err: any = new Error("Enter a valid phone number in international E.164 format (e.g. +919876543210).");
    err.code = "auth/invalid-phone-number";
    throw err;
  }
  const auth = getFirebaseAuth();
  const user = auth.currentUser;
  if (!user) {
    throw new Error("Sign in with Firebase first before enrolling a phone number as MFA.");
  }
  const session = await multiFactor(user).getSession();
  const phoneAuthProvider = new PhoneAuthProvider(auth);
  return phoneAuthProvider.verifyPhoneNumber({ phoneNumber: phoneE164, session }, verifier);
}

export async function firebaseEnrollPhoneMfaComplete(
  verificationId: string,
  verificationCode: string,
  displayName?: string
): Promise<void> {
  const auth = getFirebaseAuth();
  const user = auth.currentUser;
  if (!user) {
    throw new Error("No active Firebase session found.");
  }
  const cred = PhoneAuthProvider.credential(verificationId, verificationCode.trim());
  const assertion = PhoneMultiFactorGenerator.assertion(cred);
  await multiFactor(user).enroll(assertion, displayName?.trim() || "Primary phone");
}

export function subscribeFirebaseAuthState(callback: (user: User | null) => void): () => void {
  if (!isFirebaseConfigured()) {
    return () => {};
  }
  return onAuthStateChanged(getFirebaseAuth(), callback);
}

export async function firebaseSignOut() {
  try {
    if (isFirebaseConfigured()) {
      await signOut(getFirebaseAuth());
    }
  } catch {
    // ignore
  }
}
