module sagit/androidsyntax

go 1.23

require (
	android/soong v0.0.0
	github.com/google/blueprint v0.0.0
)

replace android/soong => ../../repos/ref/android_build_soong

replace github.com/google/blueprint => ../../repos/ref/build_blueprint
