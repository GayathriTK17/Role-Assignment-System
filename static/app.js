(function () {
  function bySel(sel) {
    return document.querySelector(sel);
  }

  function initSkillTags() {
    const input = document.querySelector("[data-skill-input]");
    const hidden = document.querySelector("[data-skill-hidden]");
    const row = document.querySelector("[data-skill-tags]");
    if (!input || !hidden || !row) return;

    let skills = [];

    function normalize(s) {
      return (s || "").trim().replace(/\s+/g, " ");
    }

    function syncHidden() {
      hidden.value = skills.join(",");
    }

    function render() {
      row.innerHTML = "";
      skills.forEach((s) => {
        const tag = document.createElement("span");
        tag.className = "tag";

        const text = document.createElement("span");
        text.textContent = s;

        const btn = document.createElement("button");
        btn.type = "button";
        btn.textContent = "×";
        btn.setAttribute("aria-label", `Remove ${s}`);
        btn.addEventListener("click", () => {
          skills = skills.filter((x) => x !== s);
          syncHidden();
          render();
        });

        tag.appendChild(text);
        tag.appendChild(btn);
        row.appendChild(tag);
      });
    }

    input.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      const next = normalize(input.value);
      if (!next) return;
      if (skills.some((x) => x.toLowerCase() === next.toLowerCase())) {
        input.value = "";
        return;
      }
      skills = [...skills, next];
      input.value = "";
      syncHidden();
      render();
    });

    syncHidden();
    render();
  }

  function initFormValidation() {
    const form = document.querySelector("form[data-validate='employee']");
    if (!form) return;

    form.addEventListener("submit", (e) => {
      const fullName = bySel("#full_name");
      const empId = bySel("#employee_id");
      const dept = bySel("#department");
      const years = bySel("#years_experience");
      const appraisal = bySel("#last_appraisal_score");
      const skillsHidden = document.querySelector("[data-skill-hidden]");
      const relocation = form.querySelector("input[name='open_to_relocation']:checked");

      const errors = [];
      if (!fullName || !fullName.value.trim()) errors.push("Full Name is required.");
      if (!empId || !empId.value.trim()) errors.push("Employee ID is required.");
      if (!dept || !dept.value.trim()) errors.push("Department is required.");

      const y = years && years.value ? Number(years.value) : NaN;
      if (!Number.isFinite(y) || y < 0 || y > 60) errors.push("Years of Experience must be between 0 and 60.");

      const a = appraisal && appraisal.value ? Number(appraisal.value) : NaN;
      if (!Number.isFinite(a) || a < 0 || a > 100) errors.push("Last Appraisal Score must be between 0 and 100.");

      const skills = skillsHidden && skillsHidden.value ? skillsHidden.value.split(",").filter(Boolean) : [];
      if (skills.length === 0) errors.push("Please add at least one skill.");

      if (!relocation) errors.push("Please select Yes or No for relocation.");

      if (errors.length) {
        e.preventDefault();
        alert(errors.join("\n"));
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSkillTags();
    initFormValidation();
  });
})();

