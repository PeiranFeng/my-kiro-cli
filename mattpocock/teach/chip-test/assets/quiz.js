(function () {
  var quiz = document.querySelector(".quiz");
  if (!quiz) return;
  var qs = quiz.querySelectorAll(".q");
  var done = 0, right = 0;
  var score = quiz.querySelector(".score");
  qs.forEach(function (q) {
    var fb = q.querySelector(".fb");
    q.querySelectorAll("button.opt").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var ok = btn.hasAttribute("data-correct");
        q.querySelectorAll("button.opt").forEach(function (b) {
          b.disabled = true;
          if (b.hasAttribute("data-correct")) b.classList.add("right");
        });
        if (!ok) btn.classList.add("wrong");
        fb.textContent = (ok ? "正确。" : "不对。") + q.getAttribute("data-explain");
        done += 1;
        if (ok) right += 1;
        if (done === qs.length && score) score.textContent = "得分：" + right + " / " + qs.length;
      });
    });
  });
})();
