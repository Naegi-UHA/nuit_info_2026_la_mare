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
    door.href = `objets.html?${new URLSearchParams({
      categorie: category,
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
  const posts = exhibitions.filter((exhibition) => exhibition.category === category);
  const fragment = document.createDocumentFragment();

  container.textContent = "";
  if (!category) {
    container.textContent = "Choisis une catégorie depuis le couloir.";
    return;
  }

  posts.forEach((post) => {
    const item = document.createElement("article");
    item.classList.add("categorie");

    const title = document.createElement("h2");
    title.classList.add("topTitle");
    title.textContent = post.title || "Sans titre";
    item.append(title);

    const door = document.createElement("div");
    door.classList.add("door");

    const doorImage = document.createElement("img");
    doorImage.src = "../images/door.png";
    doorImage.alt = `Porte vers ${post.title || "l'exposition"}`;
    door.append(doorImage);
    item.append(door);

    const carpet = document.createElement("div");
    carpet.classList.add("tapis");
    item.append(carpet);

    fragment.append(item);
  });

  if (posts.length === 0) {
    container.textContent = "Aucun post pour cette catégorie.";
    return;
  }

  container.append(fragment);
}

async function loadExhibitions(categoriesContainer, postsContainer) {
  if (!categoriesContainer && !postsContainer) {
    throw new Error("Un conteneur de catégories ou de posts est requis.");
  }

  const response = await fetch("../data.json");
  if (!response.ok) {
    throw new Error(`Impossible de charger data.json (${response.status}).`);
  }

  const exhibitions = await response.json();
  if (!Array.isArray(exhibitions)) {
    throw new TypeError("data.json doit contenir un tableau d'expositions.");
  }

  if (categoriesContainer) {
    createDoors(exhibitions, categoriesContainer);
  }
  if (postsContainer) {
    displayPosts(exhibitions, postsContainer);
  }
}
