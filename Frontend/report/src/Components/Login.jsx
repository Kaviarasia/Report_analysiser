import React, { useState } from "react";
import axios from "axios";
import { FiLock, FiEye, FiEyeOff } from "react-icons/fi";
import './Login.css';
//import medLogo from '../images/med_logo.png';
import Doctor_Image from '../images/Doctor_image.webp';

export default function Login({ onLogin }) {
const [username, setUsername] = useState("demo@example.com");
const [password, setPassword] = useState("demo123");
const [error, setError] = useState("");
const [loading, setLoading] = useState(false);
const [showPassword, setShowPassword] = useState(false);

const handleLogin = async (e) => {
e.preventDefault();
setError("");
setLoading(true);

try {
const response = await axios.post(
"http://127.0.0.1:8000/token",
`username=${encodeURIComponent(username)}&password=${encodeURIComponent(password)}`,
{
headers: {
"Content-Type": "application/x-www-form-urlencoded",
},
}
);

localStorage.setItem("token", response.data.access_token);
console.log("✅ Login success, token saved");
onLogin(response.data.access_token);
} catch (err) {
console.error("Login error:", err.response?.data || err.message);
setError("Login failed. Use: demo@example.com / demo123");
} finally {
setLoading(false);
}
};

return (
<div className="gpt-login-page">
<div className="gpt-login-container">
{/* ✅ Custom image logo */}
<div className="gpt-logo-image">
<img src={Doctor_Image} alt="Medical Logo" className="gpt-logo-img" height="150px"/>
</div>

<div className="gpt-login-title">Medical Report Analyzer</div>
<div className="gpt-login-subtitle">Wellness.com</div>

<form onSubmit={handleLogin} className="gpt-login-form">
<div className="gpt-input-wrapper">
<FiLock className="gpt-input-icon" />
<input
type="email"
value={username}
onChange={(e) => setUsername(e.target.value)}
placeholder="Email"
className="gpt-input"
disabled={loading}
/>
</div>

<div className="gpt-input-wrapper">
<FiLock className="gpt-input-icon" />
<input
type={showPassword ? "text" : "password"}
value={password}
onChange={(e) => setPassword(e.target.value)}
placeholder="Password"
className="gpt-input"
disabled={loading}
/>
<button
type="button"
className="gpt-password-toggle"
onClick={() => setShowPassword(!showPassword)}
disabled={loading}
>
{showPassword ? <FiEyeOff /> : <FiEye />}
</button>
</div>

<button
type="submit"
className="gpt-primary-btn"
disabled={loading}
>
{loading ? "Signing in..." : "Sign in"}
</button>
{error && <div className="gpt-alert">{error}</div>}
</form>

<div className="gpt-login-demo">
Demo: demo@example.com / demo123
</div>
</div>
</div>
);
}