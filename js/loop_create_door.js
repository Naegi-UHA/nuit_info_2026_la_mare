const DEFAULT_YEAR = "2026";

function createDoors(exhibitions, container) {
  const categories = [
    ...new Set(exhibitions.map((exhibition) => exhibition.category).filter(Boolean)),
  ];
  const fragment = document.createDocumentFragment();

  categories.forEach((category) => {
    const categoryElement = document.createElement("div");
    categoryElement.classList.add("categorie");

    const title = document.createElement("h2");
    title.classList.add("topTitle");
    title.textContent = category;

    const door = document.createElement("a");
    door.classList.add("door");
    door.href = `${window.location.pathname}?${new URLSearchParams({
      categorie: category,
      date: DEFAULT_YEAR,
    })}`;

    const image = document.createElement("img");
    image.src = "/images/door.png";
    image.alt = `Porte vers la catégorie ${category}`;
    door.append(image);

    const carpet = document.createElement("div");
    carpet.classList.add("tapis");

    categoryElement.append(title, door, carpet);
    fragment.append(categoryElement);
  });

  container.append(fragment);
}

function displayPosts(exhibitions, container) {
  const params = new URLSearchParams(window.location.search);
  const category = params.get("categorie");
  const year = params.get("date") || DEFAULT_YEAR;
  const posts = exhibitions.filter(
    (exhibition) =>
      exhibition.category === category && String(exhibition.date) === year,
  );
  const fragment = document.createDocumentFragment();

  container.hidden = !category;
  container.textContent = "";
  if (!category) {
    return;
  }

  posts.forEach((post) => {
    const article = document.createElement("article");
    article.classList.add("post");

    const title = document.createElement("h2");
    title.textContent = post.title || "Sans titre";
    article.append(title);

    const date = document.createElement("time");
    date.dateTime = String(post.date);
    date.textContent = String(post.date);
    article.append(date);

    const description = document.createElement("p");
    description.textContent = post.desc || "";
    article.append(description);

    if (post.img) {
      const image = document.createElement("img");
      image.src = post.img;
      image.alt = post.title || "";
      article.append(image);
    }

    fragment.append(article);
  });

  container.append(fragment);
}

async function loadExhibitions(categoriesContainer, postsContainer) {
  if (!categoriesContainer || !postsContainer) {
    throw new Error("Les conteneurs des catégories et des posts sont requis.");
  }

  const response = await fetch("data.json");
  const exhibitions = await response.json();

  createDoors(exhibitions, categoriesContainer);
  displayPosts(exhibitions, postsContainer);
}
