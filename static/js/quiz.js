document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("quizForm");
  const answersInput = document.getElementById("answersJson");
  if (!form || !answersInput) return;

  form.addEventListener("submit", () => {
    const answers = {};
    const selected = form.querySelectorAll(".quiz-answer:checked");
    selected.forEach((input) => {
      const key = input.name.replace("q-", "");
      answers[key] = input.value;
    });
    answersInput.value = JSON.stringify(answers);
  });
});
