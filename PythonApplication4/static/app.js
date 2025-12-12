(function () {
  const deletes = document.querySelectorAll("[data-confirm-delete]");
  deletes.forEach(btn => {
    btn.addEventListener("click", (e) => {
      const msg = btn.getAttribute("data-confirm-delete") || "Удалить?";
      if (!confirm(msg)) {
        e.preventDefault();
        e.stopPropagation();
      }
    });
  });
})();
