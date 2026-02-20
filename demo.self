fn add(a, b) => a + b

fn main() =>
  print("baseline add(2,3) =", add(2,3))

  persist("gen.self", @{
    fn add(a, b) => (a + b) + 100
    fn banner() => print("Loaded generated module gen.self")
  })

  load("gen.self")
  call("banner")

  forge("add", @{
    fn add(a, b) => (a + b) * 10
  })

  print("after forge add(2,3) =", add(2,3))

main()