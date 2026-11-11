<script lang="ts">
  import Tablets from "$lib/components/Tablets.svelte";
  import { fake } from "$lib/fake";
</script>

<h2>News</h2>
<Tablets items={fake.news} />
