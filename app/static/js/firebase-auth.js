
import { initializeApp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js";

import {
    getAuth,
    GoogleAuthProvider,
    signInWithPopup
} from "https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js";


const googleButton = document.getElementById("google-signin");

if (googleButton) {
    googleButton.addEventListener("click", async (event) => {
        event.preventDefault();

        googleButton.style.pointerEvents = "none";
        googleButton.style.opacity = "0.6";

        try {
            const configResponse = await fetch("/firebase-config");

            if (!configResponse.ok) {
                throw new Error("Unable to load Firebase configuration.");
            }

            const firebaseConfig = await configResponse.json();

            const firebaseApp = initializeApp(firebaseConfig);
            const auth = getAuth(firebaseApp);

            const provider = new GoogleAuthProvider();

            provider.setCustomParameters({
                prompt: "select_account"
            });

            const result = await signInWithPopup(auth, provider);

            const idToken = await result.user.getIdToken();

            const roleField = document.getElementById("role");
            const companyField = document.getElementById("company_name");

            const response = await fetch("/auth/google", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]')?.content || ""
                },
                body: JSON.stringify({
                    id_token: idToken,
                    role: roleField ? roleField.value : "",
                    company_name: companyField ? companyField.value.trim() : ""
                })
            });

            const data = await response.json();

            if (!response.ok) {
                throw new Error(
                    data.detail || "Google authentication failed."
                );
            }

            window.location.assign(data.redirect_url);

        } catch (error) {
            console.error("Google sign-in error:", error);

            let message = error.message || "Unable to sign in with Google.";

            if (error.code === "auth/unauthorized-domain") {
                message = "This domain is not authorized in Firebase Authentication.";
            } else if (error.code === "auth/popup-closed-by-user") {
                message = "Google sign-in was cancelled.";
            } else if (error.code === "auth/popup-blocked") {
                message = "Your browser blocked the Google sign-in popup. Allow popups and try again.";
            }

            alert(message);

        } finally {
            googleButton.style.pointerEvents = "";
            googleButton.style.opacity = "";
        }
    });
}
