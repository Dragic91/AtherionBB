<script lang="ts">
  import RuneDial from "$lib/components/RuneDial.svelte";
  import Tablets from "$lib/components/Tablets.svelte";
  import { fake } from "$lib/fake";
</script>

<div class="home">
  <RuneDial />
  <Tablets items={fake.news} />
</div>

<style>
  .home { display: grid; gap: 22px; justify-items: center; }
</style>
