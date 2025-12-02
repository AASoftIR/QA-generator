// Sound Effects using Web Audio API
const audioCtx = new (window.AudioContext || window.webkitAudioContext)();

function playSound(type) {
	if (audioCtx.state === "suspended") audioCtx.resume();
	const osc = audioCtx.createOscillator();
	const gain = audioCtx.createGain();
	osc.connect(gain);
	gain.connect(audioCtx.destination);

	const now = audioCtx.currentTime;

	if (type === "hover") {
		osc.type = "sine";
		osc.frequency.setValueAtTime(400, now);
		osc.frequency.exponentialRampToValueAtTime(600, now + 0.1);
		gain.gain.setValueAtTime(0.05, now);
		gain.gain.exponentialRampToValueAtTime(0.001, now + 0.1);
		osc.start(now);
		osc.stop(now + 0.1);
	} else if (type === "click") {
		osc.type = "square";
		osc.frequency.setValueAtTime(200, now);
		gain.gain.setValueAtTime(0.05, now);
		gain.gain.exponentialRampToValueAtTime(0.001, now + 0.1);
		osc.start(now);
		osc.stop(now + 0.1);
	} else if (type === "success") {
		osc.type = "triangle";
		osc.frequency.setValueAtTime(400, now);
		osc.frequency.linearRampToValueAtTime(800, now + 0.2);
		gain.gain.setValueAtTime(0.1, now);
		gain.gain.linearRampToValueAtTime(0.001, now + 0.5);
		osc.start(now);
		osc.stop(now + 0.5);
	}
}

// UI Interactions
document.addEventListener("DOMContentLoaded", () => {
	// Tabs
	const tabs = document.querySelectorAll(".tab-btn");
	tabs.forEach((tab) => {
		tab.addEventListener("click", () => {
			playSound("click");
			document
				.querySelectorAll(".tab-btn")
				.forEach((t) => t.classList.remove("active"));
			document
				.querySelectorAll(".tab-content")
				.forEach((c) => c.classList.remove("active"));
			tab.classList.add("active");
			document.getElementById(`${tab.dataset.tab}-tab`).classList.add("active");
		});
		tab.addEventListener("mouseenter", () => playSound("hover"));
	});

	// File Upload
	const fileInput = document.querySelector(".file-input");
	if (fileInput) {
		fileInput.addEventListener("change", (e) => {
			const fileName = e.target.files[0]?.name;
			if (fileName) {
				document.querySelector(".fake-btn").innerText = fileName;
				playSound("success");
			}
		});
	}

	// Generate Form
	const genForm = document.getElementById("generate-form");
	const emailModal = document.getElementById("email-modal");
	const emailForm = document.getElementById("email-form");
	const skipBtn = document.getElementById("skip-email");
	let pendingFormData = null;

	if (genForm) {
		genForm.addEventListener("submit", (e) => {
			e.preventDefault();
			playSound("click");
			pendingFormData = new FormData(genForm);
			emailModal.style.display = "flex";
		});
	}

	if (emailForm) {
		emailForm.addEventListener("submit", (e) => {
			e.preventDefault();
			const email = document.getElementById("user-email").value;
			pendingFormData.append("email", email);
			submitGeneration(pendingFormData);
		});

		skipBtn.addEventListener("click", () => {
			submitGeneration(pendingFormData);
		});
	}

	async function submitGeneration(formData) {
		const btn = genForm.querySelector('button[type="submit"]');
		const modalBtn = emailForm.querySelector('button[type="submit"]');

		btn.classList.add("loading");
		if (modalBtn) modalBtn.innerText = "Starting...";

		try {
			const res = await fetch("/generate", {
				method: "POST",
				body: formData,
			});
			const data = await res.json();
			if (data.redirect_url) {
				window.location.href = data.redirect_url;
			} else {
				alert("Error generating exam");
				btn.classList.remove("loading");
				emailModal.style.display = "none";
			}
		} catch (err) {
			console.error(err);
			alert("Something went wrong");
			btn.classList.remove("loading");
			emailModal.style.display = "none";
		}
	}

	// Exam Logic
	const examForm = document.getElementById("exam-form");
	if (examForm) {
		// Timer
		let seconds = 0;
		const timerEl = document.getElementById("timer");
		setInterval(() => {
			seconds++;
			const m = Math.floor(seconds / 60)
				.toString()
				.padStart(2, "0");
			const s = (seconds % 60).toString().padStart(2, "0");
			timerEl.innerText = `${m}:${s}`;
		}, 1000);

		// Submit
		examForm.addEventListener("submit", async (e) => {
			e.preventDefault();
			playSound("click");

			const formData = new FormData(examForm);
			const answers = {};
			for (let [key, value] of formData.entries()) {
				answers[key] = value;
			}

			const examId = examForm.dataset.id;
			const res = await fetch(`/submit/${examId}`, {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ answers }),
			});

			const data = await res.json();
			showResults(data);
		});
	}
});

function showResults(data) {
	playSound("success");
	const modal = document.getElementById("result-modal");
	const scoreDisplay = document.getElementById("score-display");
	const details = document.getElementById("detailed-results");

	scoreDisplay.innerText = `${data.score}/${data.total}`;

	let html = "";
	data.results.forEach((r, i) => {
		const status = r.is_correct ? "Correct" : "Incorrect";
		const color = r.is_correct ? "#00e676" : "#ff1744";
		html += `
            <div style="text-align:left; margin-bottom:1rem; border-bottom:1px solid #333; padding-bottom:0.5rem;">
                <p><strong>Q${i + 1}:</strong> ${r.question}</p>
                <p style="color:${color}">${status}</p>
                ${
									!r.is_correct
										? `<p style="font-size:0.9em; color:#888">Correct: ${
												r.options[r.correct_choice]
										  }</p>`
										: ""
								}
            </div>
        `;
	});

	details.innerHTML = html;
	modal.style.display = "flex";
}
