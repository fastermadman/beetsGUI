fn main() {
    println!("cargo::rerun-if-changed=src/stretch.cpp");
    println!("cargo::rerun-if-changed=vendor");
    let mut build = cc::Build::new();
    build.cpp(true).std("c++17").warnings(false).include("vendor").file("src/stretch.cpp");
    // The sums are far too slow unoptimized, also when testing.
    build.opt_level(3).compile("segue-stretch");
}
